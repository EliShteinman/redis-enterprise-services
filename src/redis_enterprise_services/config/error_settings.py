from collections.abc import Iterable
from http import HTTPStatus
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, model_validator

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorCode, ErrorKind, PublicErrorCode


class ErrorCodeRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: ErrorKind
    http_status: HTTPStatus
    shows_cluster_details: bool = False
    meaning: str


class ErrorMessages(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    internal: str
    unexpected: str
    validation: str
    traceparent: str
    trace_id: str


class ErrorDescriptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    public_code: str
    public_kind: str
    rejection_code: str
    rejection_kind: str


class ErrorSettings(TopicSettings):
    section: ClassVar[str] = "errors"
    model_config = topic_config(section=section)

    kinds: dict[ErrorKind, str]
    codes: dict[ErrorCode, ErrorCodeRule]
    public_code_by_internal_code: dict[str, ErrorCode]
    messages: ErrorMessages
    descriptions: ErrorDescriptions

    @model_validator(mode="after")
    def reject_a_code_or_kind_without_a_meaning(self) -> Self:
        missing: set[ErrorCode | ErrorKind] = ({*PublicErrorCode, *ApiErrorCode} - set(self.codes)) | (
            set(ErrorKind) - set(self.kinds)
        )
        if missing:
            raise ValueError(f"errors has no entry for {sorted(missing)}")
        return self

    def public_code_of(self, *, internal_code: str) -> ErrorCode:
        return self.public_code_by_internal_code.get(internal_code, PublicErrorCode.INTERNAL_ERROR)

    def rule_of(self, *, code: ErrorCode) -> ErrorCodeRule:
        return self.codes[code]

    def meanings_description(self, *, codes: Iterable[ErrorCode]) -> str:
        return ", ".join(f"{code} ({self.codes[code].meaning})" for code in codes)

    def kinds_description(self) -> str:
        return ", ".join(f"{kind} ({meaning})" for kind, meaning in self.kinds.items())
