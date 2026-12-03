import json
from datetime import timedelta

from redis_enterprise_services.consts.state_values import SET_EXPIRY_OPTION

NO_EXPIRY_ARGUMENT: str = ""


def finished_ttl(*, has_ended_cleanly: bool, ttl: timedelta) -> timedelta | None:
    return ttl if has_ended_cleanly else None


def expiry_seconds(*, ttl: timedelta | None) -> int | None:
    return None if ttl is None else int(ttl.total_seconds())


def set_expiry_options(*, ttl: timedelta | None) -> str:
    seconds: int | None = expiry_seconds(ttl=ttl)
    return json.dumps(obj=[] if seconds is None else [SET_EXPIRY_OPTION, str(seconds)])


def ttl_argument(*, ttl: timedelta | None) -> str:
    return NO_EXPIRY_ARGUMENT if ttl is None else str(int(ttl.total_seconds()))
