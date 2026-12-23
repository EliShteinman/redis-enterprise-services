from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.planning.update.single_site_upgrade_planner import SingleSiteUpgradePlanner
from redis_enterprise_services.planning.update.version_check import VersionCheck
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep
from redis_enterprise_services.steps.upgrade_database import UpgradeDatabaseStep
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
            )
        )
