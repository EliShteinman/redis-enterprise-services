# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.route_group import RouteGroup


class LivenessStatus(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    status: Literal["ok"] = Field(examples=["ok"])
    """ok while the process answers requests."""


def liveness() -> LivenessStatus:
    return LivenessStatus(status="ok")


def liveness_router(*, path: str) -> APIRouter:
    router: APIRouter = APIRouter(tags=[RouteGroup.HEALTH])
    router.add_api_route(path=path, endpoint=liveness, methods=["GET"])
    return router
