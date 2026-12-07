import json
from datetime import timedelta

from redis_enterprise_services.consts.state_values import SET_EXPIRY_OPTION


def ttl_if_ended_cleanly(*, has_ended_cleanly: bool, ttl: timedelta) -> timedelta | None:
    return ttl if has_ended_cleanly else None


def expiry_seconds(*, ttl: timedelta | None) -> int | None:
    return int(ttl.total_seconds()) if ttl is not None else None


def set_expiry_options(*, ttl: timedelta | None) -> str:
    seconds: int | None = expiry_seconds(ttl=ttl)
    return json.dumps(obj=[SET_EXPIRY_OPTION, str(seconds)] if seconds is not None else [])
