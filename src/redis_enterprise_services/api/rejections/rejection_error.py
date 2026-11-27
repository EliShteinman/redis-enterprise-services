from pydantic import BaseModel, Field

from redis_enterprise_services.contract.error_codes import ErrorCode, kinds_description, meanings_description
from redis_enterprise_services.enums.errors import ApiErrorCode, ErrorKind, PublicErrorCode


class FieldError(BaseModel):
    location: str = Field(
        description="Where the problem is in the request.", examples=["body.spec.database.memory_size"]
    )
    message: str = Field(description="What is wrong there.", examples=["Field required"])


class RejectionError(BaseModel):
    code: ErrorCode = Field(
        description="What kind of failure: " + meanings_description([*ApiErrorCode, *PublicErrorCode]) + ".",
        examples=["validation_error"],
    )
    kind: ErrorKind = Field(
        description="What to do with it: " + kinds_description() + ". A kind added later should be read "
        "as needs_investigation.",
        examples=["customer_fixable"],
    )
    message: str = Field(
        description="What went wrong, for people; not for parsing.",
        examples=["the request does not match the contract"],
    )
    details: list[FieldError] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Only for validation_error: every field that does not match the contract.",
    )
