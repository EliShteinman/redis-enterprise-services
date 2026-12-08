from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import crdb_creation_from_app_state
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    COMMAND_REJECTION_RESPONSES,
)
from redis_enterprise_services.api.request_examples.create_crdb_request_examples import (
    CREATE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import COMMAND_ROUTE_TAG
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.consts.api_paths import CRDB_CREATION_PATH
from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.telemetry.trace_id import current_trace_id

router: APIRouter = APIRouter(
    tags=[COMMAND_ROUTE_TAG],
    dependencies=[Depends(dependency=require_traceparent)],
    responses=COMMAND_REJECTION_RESPONSES,
)


@router.post(
    path=CRDB_CREATION_PATH,
    status_code=HTTPStatus.ACCEPTED,
    response_model=AcceptedOperation,
    responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
)
def start_crdb_creation_once(
    creation_request: Annotated[CreateCrdbRequest, Body(openapi_examples=CREATE_CRDB_REQUEST_EXAMPLES)],
    crdb_creation: Annotated[ActiveActiveDatabaseCreation, Depends(dependency=crdb_creation_from_app_state)],
) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    crdb_creation.start_once(trace_id=trace_id, creation_request=creation_request)
    return AcceptedOperation(trace_id=trace_id)
