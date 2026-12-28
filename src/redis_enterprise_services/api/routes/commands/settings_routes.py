from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import database_settings_update_from_app_state
from redis_enterprise_services.api.request_examples.update_database_settings_request_examples import (
    UPDATE_DATABASE_SETTINGS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import DATABASE_SETTINGS_UPDATE_PATH
from redis_enterprise_services.update.requests.update_database_settings_request import (
    UpdateDatabaseSettingsRequest,
)
from redis_enterprise_services.update.single_site_settings_update import SingleSiteDatabaseSettingsUpdate


def start_database_settings_update_once(
    request: Annotated[
        UpdateDatabaseSettingsRequest, Body(openapi_examples=UPDATE_DATABASE_SETTINGS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        SingleSiteDatabaseSettingsUpdate, Depends(dependency=database_settings_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


SETTINGS_ROUTERS: list[APIRouter] = [
    command_router(
        path=DATABASE_SETTINGS_UPDATE_PATH,
        endpoint=start_database_settings_update_once,
    ),
]
