from enum import StrEnum


class LockResult(StrEnum):
    ACQUIRED = "acquired"
    STILL_LOCKED = "still_locked"


class CompensationResult(StrEnum):
    COMPENSATED = "compensated"
    FAILED = "failed"
