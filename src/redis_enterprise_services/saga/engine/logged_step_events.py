import logging
from typing import Any

from redis_enterprise_services.enums.saga import StepOutcome
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError
from redis_enterprise_services.saga.contract.saga_record import StepError
from redis_enterprise_services.saga.engine.step_recorder import StepRecorder
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.prepared_saga_step import AnyPreparedStep

logger: logging.Logger = logging.getLogger(name=__name__)


def record_escalation(
    *, step: AnyPreparedStep, recorder: StepRecorder, attempts_outcome: StepOutcome
) -> None:
    if attempts_outcome is StepOutcome.FAILED:
        logger.error(
            msg=f"step {step.key} is a {step.kind.name} step that kept a result and then failed, "
            "so the saga cannot compensate it: it needs manual intervention; its own error stays"
        )
        return
    reason: str = (
        f"step {step.key} ended {attempts_outcome.value} without a kept result, "
        "so the saga cannot compensate it: it needs manual intervention"
    )
    logger.error(msg=reason)
    recorder.save_error(
        error=StepError.from_exception(error=StepNeedsManualInterventionError(message=reason))
    )


def mark_input_build_failed(*, step: PlannedStep[Any, Any], recorder: StepRecorder, error: StepError) -> None:
    logger.error(msg=f"step {step.key} could not start: {error.message}")
    recorder.mark_failed_with_error(error=error)


def forget_kept_result(*, step: AnyPreparedStep, recorder: StepRecorder) -> None:
    if step.has_result:
        logger.warning(msg=f"step {step.key} kept a result that was not found, it runs again without it")
        step.forget_result()
        recorder.clear_saved_result()
