from typing import cast

from fastapi import Request

from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.single_site_creation import SingleSiteDatabaseCreation
from redis_enterprise_services.deletion.active_active_deletion import ActiveActiveDatabaseDeletion
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.site_change.crdb_forced_site_removal import CrdbForcedSiteRemovalStarter
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.crdb_site_purge import CrdbSitePurgeStarter
from redis_enterprise_services.site_change.crdb_site_removal import CrdbSiteRemovalStarter
from redis_enterprise_services.update.active_active_password_update import (
    CrdbPasswordUpdate,
)
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.active_active_settings_update import ActiveActiveDatabaseSettingsUpdate
from redis_enterprise_services.update.active_active_upgrade import ActiveActiveDatabaseUpgrade
from redis_enterprise_services.update.single_site_password_update import (
    SingleSiteDatabasePasswordUpdate,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.single_site_settings_update import SingleSiteDatabaseSettingsUpdate
from redis_enterprise_services.update.single_site_upgrade import SingleSiteDatabaseUpgrade


def database_creation_from_app_state(request: Request) -> SingleSiteDatabaseCreation:
    return cast(SingleSiteDatabaseCreation, request.app.state.wiring.creation.database_creation)


def crdb_creation_from_app_state(request: Request) -> ActiveActiveDatabaseCreation:
    return cast(ActiveActiveDatabaseCreation, request.app.state.wiring.creation.crdb_creation)


def database_deletion_from_app_state(request: Request) -> SingleSiteDatabaseDeletion:
    return cast(SingleSiteDatabaseDeletion, request.app.state.wiring.deletion.database_deletion)


def crdb_deletion_from_app_state(request: Request) -> ActiveActiveDatabaseDeletion:
    return cast(ActiveActiveDatabaseDeletion, request.app.state.wiring.deletion.crdb_deletion)


def database_permissions_update_from_app_state(request: Request) -> SingleSiteDatabasePermissionsUpdate:
    return cast(
        SingleSiteDatabasePermissionsUpdate,
        request.app.state.wiring.permissions_update.database_permissions_update,
    )


def crdb_permissions_update_from_app_state(request: Request) -> ActiveActiveDatabasePermissionsUpdate:
    return cast(
        ActiveActiveDatabasePermissionsUpdate,
        request.app.state.wiring.permissions_update.crdb_permissions_update,
    )


def database_settings_update_from_app_state(request: Request) -> SingleSiteDatabaseSettingsUpdate:
    return cast(
        SingleSiteDatabaseSettingsUpdate,
        request.app.state.wiring.settings_update.database_settings_update,
    )


def crdb_settings_update_from_app_state(request: Request) -> ActiveActiveDatabaseSettingsUpdate:
    return cast(
        ActiveActiveDatabaseSettingsUpdate,
        request.app.state.wiring.settings_update.crdb_settings_update,
    )


def database_password_update_from_app_state(
    request: Request,
) -> SingleSiteDatabasePasswordUpdate:
    return cast(
        SingleSiteDatabasePasswordUpdate,
        request.app.state.wiring.settings_update.database_password_update,
    )


def crdb_password_update_from_app_state(request: Request) -> CrdbPasswordUpdate:
    return cast(CrdbPasswordUpdate, request.app.state.wiring.settings_update.crdb_password_update)


def database_upgrade_from_app_state(request: Request) -> SingleSiteDatabaseUpgrade:
    return cast(SingleSiteDatabaseUpgrade, request.app.state.wiring.upgrade.database_upgrade)


def crdb_upgrade_from_app_state(request: Request) -> ActiveActiveDatabaseUpgrade:
    return cast(ActiveActiveDatabaseUpgrade, request.app.state.wiring.upgrade.crdb_upgrade)


def crdb_site_addition_from_app_state(request: Request) -> CrdbSiteAdditionStarter:
    return cast(CrdbSiteAdditionStarter, request.app.state.wiring.site_change.crdb_site_addition)


def crdb_site_removal_from_app_state(request: Request) -> CrdbSiteRemovalStarter:
    return cast(CrdbSiteRemovalStarter, request.app.state.wiring.site_change.crdb_site_removal)


def crdb_forced_site_removal_from_app_state(request: Request) -> CrdbForcedSiteRemovalStarter:
    return cast(CrdbForcedSiteRemovalStarter, request.app.state.wiring.site_change.crdb_forced_site_removal)


def crdb_site_purge_from_app_state(request: Request) -> CrdbSitePurgeStarter:
    return cast(CrdbSitePurgeStarter, request.app.state.wiring.site_change.crdb_site_purge)


def operation_store_from_app_state(request: Request) -> OperationStore:
    return cast(OperationStore, request.app.state.wiring.operation_store)
