from collections.abc import Callable
from http import HTTPMethod, HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_creation_from_app_state,
    crdb_deletion_from_app_state,
    crdb_permissions_update_from_app_state,
    crdb_site_addition_from_app_state,
    crdb_site_removal_from_app_state,
    database_creation_from_app_state,
    database_deletion_from_app_state,
    database_permissions_update_from_app_state,
)
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    CRDB_CREATION_ROUTE_REJECTION_RESPONSES,
    CRDB_DELETION_ROUTE_REJECTION_RESPONSES,
    CRDB_PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
    CRDB_SITE_ADDITION_ROUTE_REJECTION_RESPONSES,
    CRDB_SITE_REMOVAL_ROUTE_REJECTION_RESPONSES,
    CREATION_ROUTE_REJECTION_RESPONSES,
    DELETION_ROUTE_REJECTION_RESPONSES,
    PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
)
from redis_enterprise_services.api.request_examples.add_crdb_site_request_examples import (
    ADD_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.create_crdb_request_examples import (
    CREATE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.create_database_request_examples import (
    CREATE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.delete_crdb_request_examples import (
    DELETE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.delete_database_request_examples import (
    DELETE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.remove_crdb_site_request_examples import (
    REMOVE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_crdb_permissions_request_examples import (
    UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route_tag import COMMAND_ROUTE_TAG
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.creation.single_site_creation import SingleSiteDatabaseCreation
from redis_enterprise_services.deletion.active_active_deletion import ActiveActiveDatabaseDeletion
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.crdb_site_removal import CrdbSiteRemovalStarter
from redis_enterprise_services.site_change.requests.add_crdb_site_request import AddCrdbSiteRequest
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest
from redis_enterprise_services.telemetry.trace_id import current_trace_id
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
)


def start_once[TRequest](*, starter: CommandStarter[TRequest, Any], request: TRequest) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    starter.start_once(trace_id=trace_id, request=request)
    return AcceptedOperation(trace_id=trace_id)


def start_database_creation_once(
    request: Annotated[CreateDatabaseRequest, Body(openapi_examples=CREATE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseCreation, Depends(dependency=database_creation_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_creation_once(
    request: Annotated[CreateCrdbRequest, Body(openapi_examples=CREATE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseCreation, Depends(dependency=crdb_creation_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_deletion_once(
    request: Annotated[DeleteDatabaseRequest, Body(openapi_examples=DELETE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseDeletion, Depends(dependency=database_deletion_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_deletion_once(
    request: Annotated[DeleteCrdbRequest, Body(openapi_examples=DELETE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseDeletion, Depends(dependency=crdb_deletion_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_permissions_update_once(
    request: Annotated[
        UpdateDatabasePermissionsRequest, Body(openapi_examples=UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        SingleSiteDatabasePermissionsUpdate, Depends(dependency=database_permissions_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_permissions_update_once(
    request: Annotated[
        UpdateCrdbPermissionsRequest, Body(openapi_examples=UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        ActiveActiveDatabasePermissionsUpdate, Depends(dependency=crdb_permissions_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_site_addition_once(
    request: Annotated[AddCrdbSiteRequest, Body(openapi_examples=ADD_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSiteAdditionStarter, Depends(dependency=crdb_site_addition_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_site_removal_once(
    request: Annotated[RemoveCrdbSiteRequest, Body(openapi_examples=REMOVE_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSiteRemovalStarter, Depends(dependency=crdb_site_removal_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def command_router(
    *,
    path: str,
    endpoint: Callable[..., AcceptedOperation],
    rejection_responses: dict[int | str, dict[str, Any]],
) -> APIRouter:
    router: APIRouter = APIRouter(
        tags=[COMMAND_ROUTE_TAG],
        dependencies=[Depends(dependency=require_traceparent)],
        responses=rejection_responses,
    )
    router.add_api_route(
        path=path,
        endpoint=endpoint,
        methods=[HTTPMethod.POST],
        status_code=HTTPStatus.ACCEPTED,
        response_model=AcceptedOperation,
        responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    )
    return router


COMMAND_ROUTERS: list[APIRouter] = [
    command_router(
        path="/v1/databases/create",
        endpoint=start_database_creation_once,
        rejection_responses=CREATION_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/crdbs/create",
        endpoint=start_crdb_creation_once,
        rejection_responses=CRDB_CREATION_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/databases/delete",
        endpoint=start_database_deletion_once,
        rejection_responses=DELETION_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/crdbs/delete",
        endpoint=start_crdb_deletion_once,
        rejection_responses=CRDB_DELETION_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/databases/permissions/update",
        endpoint=start_database_permissions_update_once,
        rejection_responses=PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/crdbs/permissions/update",
        endpoint=start_crdb_permissions_update_once,
        rejection_responses=CRDB_PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/crdbs/sites/add",
        endpoint=start_crdb_site_addition_once,
        rejection_responses=CRDB_SITE_ADDITION_ROUTE_REJECTION_RESPONSES,
    ),
    command_router(
        path="/v1/crdbs/sites/remove",
        endpoint=start_crdb_site_removal_once,
        rejection_responses=CRDB_SITE_REMOVAL_ROUTE_REJECTION_RESPONSES,
    ),
]
