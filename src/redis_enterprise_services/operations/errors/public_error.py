from typing import Self

from pydantic import BaseModel, Field

from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.exceptions.base import ErrorResource


class PublicError(BaseModel):
    code: PublicErrorCode = Field(examples=["cluster_request_failed"])
    kind: ErrorKind = Field(examples=["known_failure"])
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

    resources: list[ErrorResource] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="The cluster objects the error is about, when it is about objects: their cluster, type, "
        "uid and name. For example, the object that holds another name than the request, or the object that "
        "is attached to the database but is not in the request.",
    )

    def needing_investigation(self) -> Self:
        return self.model_copy(update={"kind": ErrorKind.NEEDS_INVESTIGATION})
