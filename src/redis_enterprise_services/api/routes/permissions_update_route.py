from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import database_permissions_update_from_app_state
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    COMMAND_REJECTION_RESPONSES,
)
from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import COMMAND_ROUTE_TAG
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.consts.api_paths import DATABASE_PERMISSIONS_UPDATE_PATH
from redis_enterprise_services.telemetry.trace_id import current_trace_id
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
)

router: APIRouter = APIRouter(
    tags=[COMMAND_ROUTE_TAG],
    dependencies=[Depends(dependency=require_traceparent)],
    responses=COMMAND_REJECTION_RESPONSES,
)


@router.post(
    path=DATABASE_PERMISSIONS_UPDATE_PATH,
    status_code=HTTPStatus.ACCEPTED,
    response_model=AcceptedOperation,
    responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
)
def start_database_permissions_update_once(
    update_request: Annotated[
        UpdateDatabasePermissionsRequest, Body(openapi_examples=UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES)
    ],
    permissions_update: Annotated[
        SingleSiteDatabasePermissionsUpdate, Depends(dependency=database_permissions_update_from_app_state)
    ],
) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    permissions_update.start_once(trace_id=trace_id, request=update_request)
    return AcceptedOperation(trace_id=trace_id)
