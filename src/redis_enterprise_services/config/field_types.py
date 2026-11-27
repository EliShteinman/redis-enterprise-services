import re
from datetime import timedelta
from typing import Annotated
from urllib.parse import SplitResult, urlsplit

from pydantic import AfterValidator, BeforeValidator, Field, SecretStr

REDIS_SCHEMES: tuple[str, ...] = ("redis", "rediss")

type Port = Annotated[int, Field(gt=0, le=65535)]

DURATION_UNITS: dict[str, timedelta] = {
    "ms": timedelta(milliseconds=1),
    "s": timedelta(seconds=1),
    "m": timedelta(minutes=1),
    "h": timedelta(hours=1),
    "d": timedelta(days=1),
}
DURATION_PATTERN: re.Pattern[str] = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h|d)")


def parse_duration(value: object) -> object:
    if isinstance(value, str) and (match := DURATION_PATTERN.fullmatch(value.strip())):
        return float(match[1]) * DURATION_UNITS[match[2]]
    return value


type Duration = Annotated[timedelta, BeforeValidator(parse_duration), Field(ge=timedelta(0))]
type PositiveDuration = Annotated[timedelta, BeforeValidator(parse_duration), Field(gt=timedelta(0))]


def reject_a_non_redis_url(url: SecretStr) -> SecretStr:
    try:
        parts: SplitResult = urlsplit(url.get_secret_value())
        port: int | None = parts.port
    except ValueError as error:
        raise ValueError("the connection string is not a valid URL") from error
    if parts.scheme not in REDIS_SCHEMES:
        raise ValueError("the connection string must start with redis:// or rediss://")
    if not parts.hostname:
        raise ValueError("the connection string has no host")
    if port == 0:
        raise ValueError("the connection string has port 0, which nothing listens on")
    return url


type RedisConnectionUrl = Annotated[SecretStr, AfterValidator(reject_a_non_redis_url)]
