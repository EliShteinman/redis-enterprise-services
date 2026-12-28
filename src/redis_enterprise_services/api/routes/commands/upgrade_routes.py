from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_upgrade_from_app_state,
    database_upgrade_from_app_state,
)
from redis_enterprise_services.api.request_examples.upgrade_crdb_request_examples import (
    UPGRADE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.upgrade_database_request_examples import (
    UPGRADE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import CRDB_UPGRADE_PATH, DATABASE_UPGRADE_PATH
from redis_enterprise_services.enums.route_group import RouteGroup
from redis_enterprise_services.update.active_active_upgrade import ActiveActiveDatabaseUpgrade
from redis_enterprise_services.update.requests.upgrade_crdb_request import UpgradeCrdbRequest
from redis_enterprise_services.update.requests.upgrade_database_request import UpgradeDatabaseRequest
from redis_enterprise_services.update.single_site_upgrade import SingleSiteDatabaseUpgrade


def start_database_upgrade_once(
    request: Annotated[UpgradeDatabaseRequest, Body(openapi_examples=UPGRADE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseUpgrade, Depends(dependency=database_upgrade_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_upgrade_once(
    request: Annotated[UpgradeCrdbRequest, Body(openapi_examples=UPGRADE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseUpgrade, Depends(dependency=crdb_upgrade_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


UPGRADE_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_UPGRADE_PATH,
        endpoint=start_database_upgrade_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_UPGRADE_PATH,
        endpoint=start_crdb_upgrade_once,
    ),
]
