# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.api.rejections.rejection_error import RejectionError


class RejectedRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    trace_id: str = Field(examples=["4bf92f3577b34da6a3ce929d0e0e4736"])
    """The trace ID of this request."""

    error: RejectionError
    """Why the request was refused."""
