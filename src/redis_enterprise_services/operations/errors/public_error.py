from typing import Self

from pydantic import BaseModel, Field

from redis_enterprise_services.contract.error_codes import kinds_description, meanings_description
from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode


class PublicError(BaseModel):
    code: PublicErrorCode = Field(
        description="What kind of failure: " + meanings_description(PublicErrorCode) + ".",
        examples=["cluster_request_failed"],
    )
    kind: ErrorKind = Field(
        description="What to do with it: " + kinds_description() + ". Every requires_manual_intervention "
        "is needs_investigation. A kind added later should be read as needs_investigation.",
        examples=["known_failure"],
    )
    message: str = Field(
        description="What went wrong, for people; not for parsing.",
        examples=[
            "POST https://cluster-a.net-a:9443/v1/bdbs was refused with status 406 (insufficient_resources)"
        ],
    )
    cluster_url: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="The cluster the error came from. Only for errors from a cluster.",
        examples=["https://cluster-a.net-a:9443"],
    )
    cluster_error_code: str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="The cluster's own error code. Only for errors from a cluster.",
        examples=["insufficient_resources"],
    )

    def needing_investigation(self) -> Self:
        return self.model_copy(update={"kind": ErrorKind.NEEDS_INVESTIGATION})
