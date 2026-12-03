from enum import IntEnum, StrEnum


class StepKind(IntEnum):
    COMPENSATABLE = 0
    PIVOT = 1
    RETRIABLE = 2


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    UNRESOLVED = "unresolved"
    COMPENSATING = "compensating"
    COMPENSATED = "compensated"
    COMPENSATION_FAILED = "compensation_failed"


class StepOutcome(StrEnum):
    DONE = "done"
    FAILED = "failed"
    REQUIRES_MANUAL_INTERVENTION = "requires_manual_intervention"
    RETRY = "retry"
    NOT_FOUND = "not_found"


class SagaStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    ROLLED_BACK = "rolled_back"
    REQUIRES_MANUAL_INTERVENTION = "requires_manual_intervention"


class ObtainedBy(StrEnum):
    KEPT = "kept"
    FOUND = "found"


class FailureCategory(StrEnum):
    TRANSIENT = "transient"
    FAILED = "failed"
    OUTCOME_UNKNOWN = "outcome_unknown"
    REQUIRES_MANUAL_INTERVENTION = "requires_manual_intervention"
