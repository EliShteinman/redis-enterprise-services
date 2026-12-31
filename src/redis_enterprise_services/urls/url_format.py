from typing import Annotated
from urllib.parse import SplitResult, urlsplit

from pydantic import AfterValidator, Field

DEFAULT_PORT_BY_SCHEME: dict[str, int] = {"http": 80, "https": 443}


def reject_an_invalid_port(url: str) -> str:
    try:
        _ = urlsplit(url).port
    except ValueError as error:
        raise ValueError(f"the URL has an invalid port: {error}") from error
    return url


type BaseUrl = Annotated[
    str,
    Field(pattern=r"^https?://[^/\s?#:]+(:[1-9][0-9]*)?(/[^\s?#]*[^/\s?#])?$"),
    AfterValidator(reject_an_invalid_port),
]
type HeaderBaseUrl = Annotated[BaseUrl, Field(pattern=r"^[!-~]*$")]
type ClusterClientUrl = Annotated[
    str,
    Field(pattern=r"^https?://[^/\s?#:]+(:[1-9][0-9]*)?(/[^\s?#]*)?$"),
    AfterValidator(reject_an_invalid_port),
]


def comparable_url(*, url: str) -> str:
    parts: SplitResult = urlsplit(url)
    port: int = parts.port or DEFAULT_PORT_BY_SCHEME[parts.scheme]
    return f"{parts.scheme}://{(parts.hostname or '').lower()}:{port}{parts.path}"


def is_same_url(*, url: str, other_url: str) -> bool:
    return comparable_url(url=url) == comparable_url(url=other_url)
