from enum import StrEnum


class LockResult(StrEnum):
    ACQUIRED = "acquired"
    STILL_LOCKED = "still_locked"


class ClusterRequestResult(StrEnum):
    ANSWERED = "answered"
    REFUSED = "refused"
    CLUSTER_FAILED = "cluster_failed"
    NO_ANSWER = "no_answer"


class CompensationResult(StrEnum):
    COMPENSATED = "compensated"
    FAILED = "failed"
