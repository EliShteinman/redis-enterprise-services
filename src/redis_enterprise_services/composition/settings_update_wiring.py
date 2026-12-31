from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_check import CrdbSettingsCheck
from redis_enterprise_services.planning.update.database_settings_check import DatabaseSettingsCheck
from redis_enterprise_services.planning.update.single_site_settings_planner import SingleSiteSettingsPlanner
from redis_enterprise_services.steps.crdb.grow_crdb_shards import GrowCrdbShardsStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbAfterPivotStep, ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_settings import UpdateCrdbSettingsStep
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep, ReadDatabaseStep
from redis_enterprise_services.steps.update_database_irreversibly import UpdateDatabaseIrreversiblyStep
from redis_enterprise_services.update.active_active_settings_update import (
    ActiveActiveDatabaseSettingsUpdate,
    ActiveActiveSettingsUpdate,
)
from redis_enterprise_services.update.single_site_settings_update import (
    SingleSiteDatabaseSettingsUpdate,
    SingleSiteSettingsUpdate,
)


class SettingsUpdateWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        database_defaults: DatabaseDefaults = DatabaseDefaults(settings=DatabaseDefaultsSettings.load())
        size_limits: DatabaseSizeLimits = DatabaseSizeLimits(limits=parts.request_limits)
        read_database_after_pivot: ReadDatabaseAfterPivotStep = ReadDatabaseAfterPivotStep(
            repositories=parts.database_fields
        )
        self.database_settings_update: SingleSiteDatabaseSettingsUpdate = starters.of(
            kind=SingleSiteSettingsUpdate(
                clusters=parts.clusters,
                size_limits=size_limits,
                database_defaults=database_defaults,
                tree_check=parts.database_tree_check,
                settings_check=DatabaseSettingsCheck(database_fields=parts.database_fields),
                planner=SingleSiteSettingsPlanner(
                    update_database=parts.creation_steps.update_database,
                    update_database_irreversibly=UpdateDatabaseIrreversiblyStep(
                        repositories=parts.database_fields, activation_waiter=parts.database_waiter
                    ),
                    read_database_after_pivot=read_database_after_pivot,
                    permissions_steps=parts.permissions_steps,
                ),
            )
        )
        self.crdb_settings_update: ActiveActiveDatabaseSettingsUpdate = starters.of(
            kind=ActiveActiveSettingsUpdate(
                clusters=parts.clusters,
                size_limits=size_limits,
                database_defaults=database_defaults,
                tree_check=parts.crdb_tree_check,
                settings_check=CrdbSettingsCheck(crdbs=parts.crdbs, database_fields=parts.database_fields),
                planner=ActiveActiveSettingsPlanner(
                    update_settings=UpdateCrdbSettingsStep(
                        crdbs=parts.crdbs,
                        database_fields=parts.database_fields,
                        crdb_tasks=parts.crdb_tasks,
                    ),
                    grow_shards=GrowCrdbShardsStep(
                        crdbs=parts.crdbs,
                        database_fields=parts.database_fields,
                        crdb_tasks=parts.crdb_tasks,
                    ),
                    read_database=ReadDatabaseStep(repositories=parts.database_fields),
                    read_database_after_pivot=read_database_after_pivot,
                    read_crdb=ReadCrdbStep(crdbs=parts.crdbs),
                    read_crdb_after_pivot=ReadCrdbAfterPivotStep(crdbs=parts.crdbs),
                    permissions_steps=parts.permissions_steps,
                ),
            )
        )
