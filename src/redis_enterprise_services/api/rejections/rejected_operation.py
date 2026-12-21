# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.enums.operation import OperationStatus


class RejectedOperation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_serialization_defaults_required=True, use_attribute_docstrings=True
    )

    trace_id: str = Field(examples=["4bf92f3577b34da6a3ce929d0e0e4736"])
    """The trace ID of the request."""

    status: OperationStatus = Field(examples=["rejected"])
    """Always rejected: nothing was changed."""

    database: None = None
    """Always null."""

    error: RejectionError
    """Why the request was refused."""
