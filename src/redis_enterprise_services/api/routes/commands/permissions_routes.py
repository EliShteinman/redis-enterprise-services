from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_permissions_update_from_app_state,
    database_permissions_update_from_app_state,
)
from redis_enterprise_services.api.request_examples.update_crdb_permissions_request_examples import (
    UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import (
    CRDB_PERMISSIONS_UPDATE_PATH,
    DATABASE_PERMISSIONS_UPDATE_PATH,
)
from redis_enterprise_services.enums.route_group import RouteGroup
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


PERMISSIONS_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_PERMISSIONS_UPDATE_PATH,
        endpoint=start_database_permissions_update_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_PERMISSIONS_UPDATE_PATH,
        endpoint=start_crdb_permissions_update_once,
    ),
]
