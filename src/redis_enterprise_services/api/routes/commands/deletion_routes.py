from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_deletion_from_app_state,
    database_deletion_from_app_state,
)
from redis_enterprise_services.api.request_examples.delete_crdb_request_examples import (
    DELETE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.delete_database_request_examples import (
    DELETE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import CRDB_DELETION_PATH, DATABASE_DELETION_PATH
from redis_enterprise_services.deletion.active_active_deletion import ActiveActiveDatabaseDeletion
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
from redis_enterprise_services.enums.route_group import RouteGroup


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


DELETION_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_DELETION_PATH,
        endpoint=start_database_deletion_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_DELETION_PATH,
        endpoint=start_crdb_deletion_once,
    ),
]
