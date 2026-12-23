from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import database_deletion_from_app_state
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    COMMAND_REJECTION_RESPONSES,
)
from redis_enterprise_services.api.request_examples.delete_database_request_examples import (
    DELETE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import COMMAND_ROUTE_TAG
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.consts.api_paths import DATABASE_DELETION_PATH
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
from redis_enterprise_services.telemetry.trace_id import current_trace_id

router: APIRouter = APIRouter(
    tags=[COMMAND_ROUTE_TAG],
    dependencies=[Depends(dependency=require_traceparent)],
    responses=COMMAND_REJECTION_RESPONSES,
)


@router.post(
    path=DATABASE_DELETION_PATH,
    status_code=HTTPStatus.ACCEPTED,
    response_model=AcceptedOperation,
    responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
)
def start_database_deletion_once(
    deletion_request: Annotated[
        DeleteDatabaseRequest, Body(openapi_examples=DELETE_DATABASE_REQUEST_EXAMPLES)
    ],
    database_deletion: Annotated[
        SingleSiteDatabaseDeletion, Depends(dependency=database_deletion_from_app_state)
    ],
) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    database_deletion.start_once(trace_id=trace_id, request=deletion_request)
    return AcceptedOperation(trace_id=trace_id)
