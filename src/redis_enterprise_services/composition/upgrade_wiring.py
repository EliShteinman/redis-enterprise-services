from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.planning.update.active_active_upgrade_planner import ActiveActiveUpgradePlanner
from redis_enterprise_services.planning.update.single_site_upgrade_planner import SingleSiteUpgradePlanner
from redis_enterprise_services.planning.update.version_check import VersionCheck
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbAfterPivotStep
from redis_enterprise_services.steps.crdb.upgrade_crdb import UpgradeCrdbStep
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep
from redis_enterprise_services.steps.upgrade_database import UpgradeDatabaseStep
from redis_enterprise_services.update.active_active_upgrade import (
    ActiveActiveDatabaseUpgrade,
    ActiveActiveUpgrade,
)
from redis_enterprise_services.update.single_site_upgrade import SingleSiteDatabaseUpgrade, SingleSiteUpgrade


class UpgradeWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        version_check: VersionCheck = VersionCheck(
            database_fields=parts.database_fields, supported_versions=parts.supported_versions
        )
        read_database_after_pivot: ReadDatabaseAfterPivotStep = ReadDatabaseAfterPivotStep(
            repositories=parts.database_fields
        )
        self.database_upgrade: SingleSiteDatabaseUpgrade = starters.of(
            name=OperationName.DATABASE_UPGRADE,
            kind=SingleSiteUpgrade(
                clusters=parts.clusters,
                tree_check=parts.database_tree_check,
                version_check=version_check,
                planner=SingleSiteUpgradePlanner(
                    upgrade_database=UpgradeDatabaseStep(
                        repositories=parts.database_fields,
                        upgrade_waiter=parts.database_upgrade_waiter,
                        activation_waiter=parts.database_waiter,
                    ),
                    read_database_after_pivot=read_database_after_pivot,
                    permissions_steps=parts.permissions_steps,
                ),
            ),
        )
        self.crdb_upgrade: ActiveActiveDatabaseUpgrade = starters.of(
            name=OperationName.CRDB_UPGRADE,
            kind=ActiveActiveUpgrade(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                version_check=version_check,
                planner=ActiveActiveUpgradePlanner(
                    upgrade_crdb=UpgradeCrdbStep(
                        crdbs=parts.crdbs,
                        database_fields=parts.database_fields,
                        crdb_tasks=parts.crdb_tasks,
                    ),
                    read_database_after_pivot=read_database_after_pivot,
                    read_crdb_after_pivot=ReadCrdbAfterPivotStep(crdbs=parts.crdbs),
                    permissions_steps=parts.permissions_steps,
                ),
            ),
        )
