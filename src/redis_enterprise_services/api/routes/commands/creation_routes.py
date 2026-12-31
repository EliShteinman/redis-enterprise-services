from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_creation_from_app_state,
    database_creation_from_app_state,
)
from redis_enterprise_services.api.request_examples.create_crdb_request_examples import (
    CREATE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.create_database_request_examples import (
    CREATE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import CRDB_CREATION_PATH, DATABASE_CREATION_PATH
from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.creation.single_site_creation import SingleSiteDatabaseCreation
from redis_enterprise_services.enums.route_group import RouteGroup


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


CREATION_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_CREATION_PATH,
        endpoint=start_database_creation_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_CREATION_PATH,
        endpoint=start_crdb_creation_once,
    ),
]
