from redis_enterprise_services.enums.saga import FailureCategory, StepKind, StepOutcome
from redis_enterprise_services.saga.engine.step_recorder import StepRecorder

FINDINGS_THAT_REPLACE_THE_STEP_ERROR: frozenset[FailureCategory] = frozenset(
    {FailureCategory.FAILED, FailureCategory.REQUIRES_MANUAL_INTERVENTION}
)


OUTCOME_OF_FIND_ERROR: dict[FailureCategory, StepOutcome] = {
    FailureCategory.TRANSIENT: StepOutcome.RETRY,
    FailureCategory.FAILED: StepOutcome.FAILED,
    FailureCategory.OUTCOME_UNKNOWN: StepOutcome.REQUIRES_MANUAL_INTERVENTION,
    FailureCategory.REQUIRES_MANUAL_INTERVENTION: StepOutcome.REQUIRES_MANUAL_INTERVENTION,
}


def mark_outcome(*, recorder: StepRecorder, outcome: StepOutcome) -> None:
    if outcome is StepOutcome.DONE:
        recorder.mark_done()
    elif outcome is StepOutcome.REQUIRES_MANUAL_INTERVENTION:
        recorder.mark_unresolved()
    else:
        recorder.mark_failed()


def outcome_when_not_found(*, failure: FailureCategory, has_result: bool, kind: StepKind) -> StepOutcome:
    if not has_result:
        return StepOutcome.RETRY
    if failure is FailureCategory.TRANSIENT:
        return (
            StepOutcome.RETRY if kind is StepKind.COMPENSATABLE else StepOutcome.REQUIRES_MANUAL_INTERVENTION
        )
    if failure is FailureCategory.OUTCOME_UNKNOWN:
        return StepOutcome.REQUIRES_MANUAL_INTERVENTION
    return StepOutcome.FAILED


def outcome_when_attempts_run_out(*, had_unknown_outcome: bool) -> StepOutcome:
    return StepOutcome.REQUIRES_MANUAL_INTERVENTION if had_unknown_outcome else StepOutcome.FAILED


def escalated_outcome(*, outcome: StepOutcome, has_result: bool, kind: StepKind) -> StepOutcome:
    if is_uncompensatable_failure(outcome=outcome, has_result=has_result, kind=kind):
        return StepOutcome.REQUIRES_MANUAL_INTERVENTION
    if is_compensatable_success_without_result(outcome=outcome, has_result=has_result, kind=kind):
        return StepOutcome.REQUIRES_MANUAL_INTERVENTION
    return outcome


def is_uncompensatable_failure(*, outcome: StepOutcome, has_result: bool, kind: StepKind) -> bool:
    return outcome is StepOutcome.FAILED and has_result and kind is not StepKind.COMPENSATABLE


def is_compensatable_success_without_result(
    *, outcome: StepOutcome, has_result: bool, kind: StepKind
) -> bool:
    return outcome is StepOutcome.DONE and not has_result and kind is StepKind.COMPENSATABLE
