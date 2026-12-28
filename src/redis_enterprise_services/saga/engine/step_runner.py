import logging
from time import monotonic
from typing import Any

from pydantic import ValidationError

from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.enums.saga import FailureCategory, StepOutcome
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.saga.contract.failure import FailureClassifier
from redis_enterprise_services.saga.contract.saga_record import StepError
from redis_enterprise_services.saga.engine.logged_step_events import (
    forget_kept_result,
    mark_input_build_failed,
    record_escalation,
)
from redis_enterprise_services.saga.engine.step_outcomes import (
    FINDINGS_THAT_REPLACE_THE_STEP_ERROR,
    OUTCOME_OF_FIND_ERROR,
    escalated_outcome,
    mark_outcome,
    outcome_when_attempts_run_out,
    outcome_when_not_found,
)
from redis_enterprise_services.saga.engine.step_recorder import StepRecorder
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.prepared_saga_step import AnyPreparedStep
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.telemetry.service_metrics import count_failed_step_attempt, count_step_end
from redis_enterprise_services.timing.paced_attempts import paced_attempts
from redis_enterprise_services.timing.sleep import Sleep

logger: logging.Logger = logging.getLogger(name=__name__)


class StepRunner:
    def __init__(self, *, settings: SagaSettings, classifier: FailureClassifier, sleep: Sleep) -> None:
        self._settings: SagaSettings = settings
        self._classifier: FailureClassifier = classifier
        self._sleep: Sleep = sleep

    def start(
        self, *, step: PlannedStep[Any, Any], step_results: StepResults, recorder: StepRecorder
    ) -> AnyPreparedStep | None:
        logger.info(msg=f"step {step.key} started")
        try:
            prepared: AnyPreparedStep = step.prepare(step_results=step_results)
        except RedisEnterpriseServicesError as error:
            mark_input_build_failed(step=step, recorder=recorder, error=StepError.from_exception(error=error))
            return None
        except ValidationError as error:
            logger.error(msg=f"the input of step {step.key} is not valid: {error}")
            mark_input_build_failed(
                step=step, recorder=recorder, error=StepError.from_input_validation_error(error=error)
            )
            return None
        recorder.mark_running(step_input=prepared.step_input)
        return prepared

    def run_to_outcome(self, *, step: AnyPreparedStep, recorder: StepRecorder) -> StepOutcome:
        started_at: float = monotonic()
        attempts_outcome: StepOutcome = self._run_with_retries(step=step, recorder=recorder)
        outcome: StepOutcome = escalated_outcome(
            outcome=attempts_outcome, has_result=step.has_result, kind=step.kind
        )
        if outcome is not attempts_outcome:
            record_escalation(step=step, recorder=recorder, attempts_outcome=attempts_outcome)
        mark_outcome(recorder=recorder, outcome=outcome)
        logger.info(msg=f"step {step.key} ended {outcome.value}")
        count_step_end(step=step.step_name, outcome=outcome, seconds=monotonic() - started_at)
        return outcome

    def _run_with_retries(self, *, step: AnyPreparedStep, recorder: StepRecorder) -> StepOutcome:
        had_unknown_outcome: bool = False
        for _attempt in paced_attempts(retry=self._settings.step_retry, sleep=self._sleep):
            forget_kept_result(step=step, recorder=recorder)
            error: RedisEnterpriseServicesError | None = attempt_execution(step=step, recorder=recorder)
            if error is None:
                return StepOutcome.DONE
            failure: FailureCategory = self._record_failed_attempt(step=step, recorder=recorder, error=error)
            outcome: StepOutcome = self._outcome_after_failure(
                step=step, recorder=recorder, failure=failure, had_unknown_outcome=had_unknown_outcome
            )
            if outcome is not StepOutcome.RETRY:
                return outcome
            had_unknown_outcome = had_unknown_outcome or failure is FailureCategory.OUTCOME_UNKNOWN
        return outcome_when_attempts_run_out(had_unknown_outcome=had_unknown_outcome)

    def _record_failed_attempt(
        self, *, step: AnyPreparedStep, recorder: StepRecorder, error: RedisEnterpriseServicesError
    ) -> FailureCategory:
        logger.warning(msg=f"an attempt of step {step.key} failed: {error.coded_message()}")
        recorder.save_error(error=StepError.from_exception(error=error))
        category: FailureCategory = self._classifier.classify_step_error(error=error)
        count_failed_step_attempt(step=step.step_name, error=error, category=category)
        return category

    def _outcome_after_failure(
        self,
        *,
        step: AnyPreparedStep,
        recorder: StepRecorder,
        failure: FailureCategory,
        had_unknown_outcome: bool,
    ) -> StepOutcome:
        if failure is FailureCategory.REQUIRES_MANUAL_INTERVENTION or had_unknown_outcome:
            return StepOutcome.REQUIRES_MANUAL_INTERVENTION
        if failure is not FailureCategory.OUTCOME_UNKNOWN and not step.has_result:
            return StepOutcome.FAILED if failure is FailureCategory.FAILED else StepOutcome.RETRY
        return self._outcome_from_finding(step=step, recorder=recorder, failure=failure)

    def _outcome_from_finding(
        self, *, step: AnyPreparedStep, recorder: StepRecorder, failure: FailureCategory
    ) -> StepOutcome:
        found: StepOutcome = self._find_outcome(step=step, recorder=recorder)
        if found is not StepOutcome.NOT_FOUND:
            return found
        outcome: StepOutcome = outcome_when_not_found(
            failure=failure, has_result=step.has_result, kind=step.kind
        )
        if outcome is StepOutcome.REQUIRES_MANUAL_INTERVENTION:
            logger.error(msg=f"step {step.key} kept a result, and its {failure.value} outcome was not found")
        return outcome

    def _find_outcome(self, *, step: AnyPreparedStep, recorder: StepRecorder) -> StepOutcome:
        for _attempt in paced_attempts(retry=self._settings.step_retry, sleep=self._sleep):
            outcome: StepOutcome = self._find_outcome_once(step=step, recorder=recorder)
            if outcome is not StepOutcome.RETRY:
                return outcome
        logger.error(msg=f"finding the outcome of step {step.key} kept failing on transient errors")
        return StepOutcome.REQUIRES_MANUAL_INTERVENTION

    def _find_outcome_once(self, *, step: AnyPreparedStep, recorder: StepRecorder) -> StepOutcome:
        try:
            found: bool = step.find_outcome(on_result_kept=recorder.save_result)
        except RedisEnterpriseServicesError as error:
            return self._outcome_of_find_error(step=step, recorder=recorder, error=error)
        return StepOutcome.DONE if found else StepOutcome.NOT_FOUND

    def _outcome_of_find_error(
        self, *, step: AnyPreparedStep, recorder: StepRecorder, error: RedisEnterpriseServicesError
    ) -> StepOutcome:
        category: FailureCategory = self._classifier.classify_find_outcome_error(error=error)
        outcome: StepOutcome = OUTCOME_OF_FIND_ERROR[category]
        if category in FINDINGS_THAT_REPLACE_THE_STEP_ERROR:
            logger.error(
                msg=f"finding the outcome of step {step.key} showed {category.value}, which replaces the "
                f"step's error: {error.coded_message()}"
            )
            recorder.save_error(error=StepError.from_exception(error=error))
            return outcome
        logger.log(
            level=logging.WARNING if outcome is StepOutcome.RETRY else logging.ERROR,
            msg=f"finding the outcome of step {step.key} failed ({category.value}), the step's own "
            f"error stays: {error.coded_message()}",
        )
        return outcome


def attempt_execution(
    *, step: AnyPreparedStep, recorder: StepRecorder
) -> RedisEnterpriseServicesError | None:
    try:
        step.execute(on_result_kept=recorder.save_result)
    except RedisEnterpriseServicesError as error:
        return error
    return None
