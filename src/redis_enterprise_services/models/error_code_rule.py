from http import HTTPStatus

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.errors import ErrorKind


class ErrorCodeRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ErrorKind
    http_status: HTTPStatus
    shows_cluster_details: bool = False
    meaning: str
