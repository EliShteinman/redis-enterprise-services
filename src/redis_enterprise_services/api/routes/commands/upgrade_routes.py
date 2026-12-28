from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import database_upgrade_from_app_state
from redis_enterprise_services.api.request_examples.upgrade_database_request_examples import (
    UPGRADE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import DATABASE_UPGRADE_PATH
from redis_enterprise_services.update.requests.upgrade_database_request import UpgradeDatabaseRequest
from redis_enterprise_services.update.single_site_upgrade import SingleSiteDatabaseUpgrade


def start_database_upgrade_once(
    request: Annotated[UpgradeDatabaseRequest, Body(openapi_examples=UPGRADE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseUpgrade, Depends(dependency=database_upgrade_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


UPGRADE_ROUTERS: list[APIRouter] = [
    command_router(
        path=DATABASE_UPGRADE_PATH,
        endpoint=start_database_upgrade_once,
    ),
]
