from enum import StrEnum


class OperationStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"
    REQUIRES_MANUAL_INTERVENTION = "requires_manual_intervention"


class ResourceType(StrEnum):
    CRDB = "crdb"
    DATABASE = "database"
    ACL = "acl"
    ROLE = "role"
    USER = "user"
    PERMISSIONS = "permissions"


class FinalizeAbandonedResult(StrEnum):
    FINALIZED = "finalized"
    NOT_ABANDONED = "not_abandoned"
    SAGA_CHANGED = "saga_changed"
