# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_none
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.exceptions.base import DivergedField, ErrorField, ErrorResource


class PublicError(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    code: PublicErrorCode = Field(examples=["cluster_request_failed"])
    kind: ErrorKind = Field(examples=["known_failure"])
    message: str = Field(
        examples=[
            "POST https://cluster-a.net-a:9443/v1/bdbs was refused with status 406 (insufficient_resources)"
        ]
    )
    """What went wrong, for people; not for parsing."""

    cluster_url: str | None = Field(
        default=None, exclude_if=lambda value: value is None, examples=["https://cluster-a.net-a:9443"]
    )
    """The cluster the error came from. Only for errors from a cluster."""

    cluster_error_code: str | None = Field(
        default=None, exclude_if=lambda value: value is None, examples=["insufficient_resources"]
    )
    """The cluster's own error code. Only for errors from a cluster."""

    resources: list[ErrorResource] | None = Field(default=None, exclude_if=is_none)
    """The cluster objects the error is about, when it is about objects: their cluster, type, uid and name.
    For example, the object that holds another name than the request, or the object that is attached to the
    database but is not in the request."""

    fields: list[ErrorField] | None = Field(default=None, exclude_if=is_none)
    """The fields the error is about, when it is about the values of fields: each with the value the cluster
    holds and the value the request asks for."""

    diverged_fields: list[DivergedField] | None = Field(default=None, exclude_if=is_none)
    """The fields that differ between the sites of an Active-Active database, when the error is about such a
    difference: each with the stored value and the value on every site."""

    def needing_investigation(self) -> Self:
        return self.model_copy(update={"kind": ErrorKind.NEEDS_INVESTIGATION})
