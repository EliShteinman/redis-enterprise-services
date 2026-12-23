from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.update.database_settings_check import DatabaseSettingsCheck
from redis_enterprise_services.planning.update.single_site_settings_planner import SingleSiteSettingsPlanner
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep
from redis_enterprise_services.steps.update_database_irreversibly import UpdateDatabaseIrreversiblyStep
from redis_enterprise_services.update.single_site_settings_update import (
    SingleSiteDatabaseSettingsUpdate,
    SingleSiteSettingsUpdate,
)


class SettingsUpdateWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        self.database_settings_update: SingleSiteDatabaseSettingsUpdate = starters.of(
            kind=SingleSiteSettingsUpdate(
                clusters=parts.clusters,
                database_defaults=DatabaseDefaults(settings=DatabaseDefaultsSettings.load()),
                tree_check=parts.database_tree_check,
                settings_check=DatabaseSettingsCheck(database_fields=parts.database_fields),
                planner=SingleSiteSettingsPlanner(
                    update_database=parts.creation_steps.update_database,
                    update_database_irreversibly=UpdateDatabaseIrreversiblyStep(
                        repositories=parts.database_fields, activation_waiter=parts.database_waiter
                    ),
                    read_database_after_pivot=ReadDatabaseAfterPivotStep(repositories=parts.database_fields),
                    permissions_steps=parts.permissions_steps,
                ),
            )
        )
