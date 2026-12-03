from enum import StrEnum


class OperationStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"
    REQUIRES_MANUAL_INTERVENTION = "requires_manual_intervention"


class FinalizeAbandonedResult(StrEnum):
    FINALIZED = "finalized"
    NOT_ABANDONED = "not_abandoned"
    SAGA_CHANGED = "saga_changed"
    NO_OPERATION_RECORD = "no_operation_record"
