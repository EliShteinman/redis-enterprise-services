from typing import cast

from fastapi import Request

from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.database_creation import DatabaseCreation
from redis_enterprise_services.operations.operation_store import OperationStore


def database_creation_from_app_state(request: Request) -> DatabaseCreation:
    return cast(DatabaseCreation, request.app.state.wiring.database_creation)


def api_settings_from_app_state(request: Request) -> ApiSettings:
    return cast(ApiSettings, request.app.state.api_settings)


def errors_from_app_state(request: Request) -> ErrorSettings:
    return cast(ErrorSettings, request.app.state.errors)


def operation_store_from_app_state(request: Request) -> OperationStore:
    return cast(OperationStore, request.app.state.wiring.operation_store)
