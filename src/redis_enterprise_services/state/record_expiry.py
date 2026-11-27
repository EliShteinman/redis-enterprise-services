from datetime import timedelta

NO_EXPIRY_ARGUMENT: str = ""


def finished_ttl(*, has_ended_cleanly: bool, ttl: timedelta) -> timedelta | None:
    return ttl if has_ended_cleanly else None


def ttl_argument(*, ttl: timedelta | None) -> str:
    return NO_EXPIRY_ARGUMENT if ttl is None else str(int(ttl.total_seconds()))
