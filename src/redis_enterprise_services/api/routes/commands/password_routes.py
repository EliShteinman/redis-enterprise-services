from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_password_update_from_app_state,
    database_password_update_from_app_state,
)
from redis_enterprise_services.api.request_examples.update_crdb_password_request_examples import (
    UPDATE_CRDB_PASSWORD_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_password_request_examples import (
    UPDATE_DATABASE_PASSWORD_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import (
    CRDB_DEFAULT_USER_UPDATE_PATH,
    DATABASE_DEFAULT_USER_UPDATE_PATH,
)
from redis_enterprise_services.enums.route_group import RouteGroup
from redis_enterprise_services.update.active_active_password_update import CrdbPasswordUpdate
from redis_enterprise_services.update.requests.update_crdb_password_request import UpdateCrdbPasswordRequest
from redis_enterprise_services.update.requests.update_database_password_request import (
    UpdateDatabasePasswordRequest,
)
from redis_enterprise_services.update.single_site_password_update import SingleSiteDatabasePasswordUpdate


def start_database_password_update_once(
    request: Annotated[
        UpdateDatabasePasswordRequest,
        Body(openapi_examples=UPDATE_DATABASE_PASSWORD_REQUEST_EXAMPLES),
    ],
    starter: Annotated[
        SingleSiteDatabasePasswordUpdate,
        Depends(dependency=database_password_update_from_app_state),
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_password_update_once(
    request: Annotated[
        UpdateCrdbPasswordRequest,
        Body(openapi_examples=UPDATE_CRDB_PASSWORD_REQUEST_EXAMPLES),
    ],
    starter: Annotated[CrdbPasswordUpdate, Depends(dependency=crdb_password_update_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


PASSWORD_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_DEFAULT_USER_UPDATE_PATH,
        endpoint=start_database_password_update_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_DEFAULT_USER_UPDATE_PATH,
        endpoint=start_crdb_password_update_once,
    ),
]
