# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.errors import ErrorCode, ErrorKind


class FieldError(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    location: str = Field(examples=["body.spec.database.memory_size"])
    """Where the problem is in the request."""

    message: str = Field(examples=["Field required"])
    """What is wrong there."""


class RejectionError(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    code: ErrorCode = Field(examples=["validation_error"])
    kind: ErrorKind = Field(examples=["customer_fixable"])
    message: str = Field(examples=["the request does not match the contract"])
    """What went wrong, for people; not for parsing."""

    details: list[FieldError] | None = Field(default=None, exclude_if=is_none)
    """Only for validation_error: every field that does not match the contract."""
