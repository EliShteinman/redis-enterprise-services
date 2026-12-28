import logging

from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.enums.measured_result import CompensationResult
from redis_enterprise_services.enums.saga import FailureCategory, ObtainedBy, StepKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.saga.contract.failure import FailureClassifier
from redis_enterprise_services.saga.contract.saga_record import StepError
from redis_enterprise_services.saga.engine.step_recorder import StepRecorder
from redis_enterprise_services.saga.plan.prepared_saga_step import AnyPreparedStep
from redis_enterprise_services.telemetry.service_metrics import count_compensation
from redis_enterprise_services.timing.paced_attempts import paced_attempts
from redis_enterprise_services.timing.sleep import Sleep

logger: logging.Logger = logging.getLogger(name=__name__)


RETRIED_COMPENSATION_FAILURES: frozenset[FailureCategory] = frozenset(
    {FailureCategory.TRANSIENT, FailureCategory.OUTCOME_UNKNOWN}
)


class Compensator:
    def __init__(self, *, settings: SagaSettings, classifier: FailureClassifier, sleep: Sleep) -> None:
        self._settings: SagaSettings = settings
        self._classifier: FailureClassifier = classifier
        self._sleep: Sleep = sleep

    def compensate_in_reverse(self, *, prepared_steps: list[tuple[AnyPreparedStep, StepRecorder]]) -> bool:
        compensated_each: list[bool] = [
            self._compensate_step(step=step, recorder=recorder)
            for step, recorder in steps_to_compensate(prepared_steps=prepared_steps)
        ]
        return all(compensated_each)

    def _compensate_step(self, *, step: AnyPreparedStep, recorder: StepRecorder) -> bool:
        warn_if_found_not_kept(step=step)
        recorder.mark_compensating()
        error: RedisEnterpriseServicesError | None = self._error_after_compensation_attempts(step=step)
        if error is not None:
            logger.error(msg=f"compensation of {step.key} gave up: {error.coded_message()}")
            recorder.mark_compensation_failed(error=StepError.from_exception(error=error))
            count_compensation(step=step.step_name, result=CompensationResult.FAILED)
            return False
        logger.info(msg=f"step {step.key} compensated")
        recorder.mark_compensated()
        count_compensation(step=step.step_name, result=CompensationResult.COMPENSATED)
        return True

    def _error_after_compensation_attempts(
        self, *, step: AnyPreparedStep
    ) -> RedisEnterpriseServicesError | None:
        error: RedisEnterpriseServicesError | None = None
        for _attempt in paced_attempts(retry=self._settings.compensation_retry, sleep=self._sleep):
            error = attempt_compensation(step=step)
            if error is None:
                return None
            logger.warning(msg=f"a compensation attempt of {step.key} failed: {error.coded_message()}")
            if not self._is_retried(error=error):
                return error
        return error

    def _is_retried(self, *, error: RedisEnterpriseServicesError) -> bool:
        return self._classifier.classify_step_error(error=error) in RETRIED_COMPENSATION_FAILURES


def attempt_compensation(*, step: AnyPreparedStep) -> RedisEnterpriseServicesError | None:
    try:
        step.compensate()
    except RedisEnterpriseServicesError as error:
        return error
    return None


def steps_to_compensate(
    *, prepared_steps: list[tuple[AnyPreparedStep, StepRecorder]]
) -> list[tuple[AnyPreparedStep, StepRecorder]]:
    return [
        (step, recorder)
        for step, recorder in reversed(prepared_steps)
        if step.kind is StepKind.COMPENSATABLE and step.has_result
    ]


def warn_if_found_not_kept(*, step: AnyPreparedStep) -> None:
    if step.obtained_by is ObtainedBy.FOUND:
        logger.warning(
            msg=f"compensating {step.key}, which was found by find_outcome, not kept by execute, "
            "and may not be ours"
        )
