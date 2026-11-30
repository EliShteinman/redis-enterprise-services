from typing import cast

from fastapi import Request

from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.single_site_creation import SingleSiteDatabaseCreation
from redis_enterprise_services.deletion.active_active_deletion import ActiveActiveDatabaseDeletion
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
)


def database_creation_from_app_state(request: Request) -> SingleSiteDatabaseCreation:
    return cast(SingleSiteDatabaseCreation, request.app.state.wiring.database_creation)


def crdb_creation_from_app_state(request: Request) -> ActiveActiveDatabaseCreation:
    return cast(ActiveActiveDatabaseCreation, request.app.state.wiring.crdb_creation)


def database_deletion_from_app_state(request: Request) -> SingleSiteDatabaseDeletion:
    return cast(SingleSiteDatabaseDeletion, request.app.state.wiring.database_deletion)


def crdb_deletion_from_app_state(request: Request) -> ActiveActiveDatabaseDeletion:
    return cast(ActiveActiveDatabaseDeletion, request.app.state.wiring.crdb_deletion)


def database_permissions_update_from_app_state(request: Request) -> SingleSiteDatabasePermissionsUpdate:
    return cast(SingleSiteDatabasePermissionsUpdate, request.app.state.wiring.database_permissions_update)


def crdb_permissions_update_from_app_state(request: Request) -> ActiveActiveDatabasePermissionsUpdate:
    return cast(ActiveActiveDatabasePermissionsUpdate, request.app.state.wiring.crdb_permissions_update)


def operation_store_from_app_state(request: Request) -> OperationStore:
    return cast(OperationStore, request.app.state.wiring.operation_store)


def api_settings_from_app_state(request: Request) -> ApiSettings:
    return cast(ApiSettings, request.app.state.api_settings)


def errors_from_app_state(request: Request) -> ErrorSettings:
    return cast(ErrorSettings, request.app.state.errors)
