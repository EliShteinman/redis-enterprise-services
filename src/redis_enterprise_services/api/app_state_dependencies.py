from typing import cast

from fastapi import Request

from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.creation.database_creation import DatabaseCreation
from redis_enterprise_services.operations.operation_store import OperationStore


def database_creation_from_app_state(request: Request) -> DatabaseCreation:
    return cast(DatabaseCreation, request.app.state.wiring.database_creation)


def config_from_app_state(request: Request) -> ServiceConfig:
    return cast(ServiceConfig, request.app.state.wiring.config)


def operation_store_from_app_state(request: Request) -> OperationStore:
    return cast(OperationStore, request.app.state.wiring.operation_store)
