from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_check import CrdbSettingsCheck
from redis_enterprise_services.planning.update.database_settings_check import DatabaseSettingsCheck
from redis_enterprise_services.planning.update.default_user_password_rules import DefaultUserPasswordRules
from redis_enterprise_services.planning.update.single_site_settings_planner import SingleSiteSettingsPlanner
from redis_enterprise_services.steps.crdb.grow_crdb_shards import GrowCrdbShardsStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbAfterPivotStep, ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_settings import UpdateCrdbSettingsStep
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep, ReadDatabaseStep
from redis_enterprise_services.steps.set_default_user_password import SetDefaultUserPasswordStep
from redis_enterprise_services.steps.update_database_irreversibly import UpdateDatabaseIrreversiblyStep
from redis_enterprise_services.update.active_active_password_update import (
    ActiveActivePasswordUpdate,
    CrdbPasswordUpdate,
)
from redis_enterprise_services.update.active_active_settings_update import (
    ActiveActiveDatabaseSettingsUpdate,
    ActiveActiveSettingsUpdate,
)
from redis_enterprise_services.update.single_site_password_update import (
    SingleSiteDatabasePasswordUpdate,
    SingleSitePasswordUpdate,
)
from redis_enterprise_services.update.single_site_settings_update import (
    SingleSiteDatabaseSettingsUpdate,
    SingleSiteSettingsUpdate,
)


class SettingsUpdateWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        database_defaults: DatabaseDefaults = DatabaseDefaults(settings=DatabaseDefaultsSettings.load())
        size_limits: DatabaseSizeLimits = DatabaseSizeLimits(limits=parts.request_limits)
        password_rules: DefaultUserPasswordRules = DefaultUserPasswordRules(limits=parts.request_limits)
        read_database_after_pivot: ReadDatabaseAfterPivotStep = ReadDatabaseAfterPivotStep(
            repositories=parts.database_fields
        )
        set_default_user_password: SetDefaultUserPasswordStep = SetDefaultUserPasswordStep(
            repositories=parts.database_fields, activation_waiter=parts.database_waiter
        )
        update_database_irreversibly: UpdateDatabaseIrreversiblyStep = UpdateDatabaseIrreversiblyStep(
            repositories=parts.database_fields, activation_waiter=parts.database_waiter
        )
        single_site_planner: SingleSiteSettingsPlanner = SingleSiteSettingsPlanner(
            update_database=parts.creation_steps.update_database,
            update_database_irreversibly=update_database_irreversibly,
            read_database_after_pivot=read_database_after_pivot,
            permissions_steps=parts.permissions_steps,
        )
        password_planner: SingleSiteSettingsPlanner = SingleSiteSettingsPlanner(
            update_database=set_default_user_password,
            update_database_irreversibly=update_database_irreversibly,
            read_database_after_pivot=read_database_after_pivot,
            permissions_steps=parts.permissions_steps,
        )
        active_active_planner: ActiveActiveSettingsPlanner = ActiveActiveSettingsPlanner(
            update_settings=UpdateCrdbSettingsStep(
                crdbs=parts.crdbs, database_fields=parts.database_fields, crdb_tasks=parts.crdb_tasks
            ),
            set_default_user_password=set_default_user_password,
            grow_shards=GrowCrdbShardsStep(
                crdbs=parts.crdbs, database_fields=parts.database_fields, crdb_tasks=parts.crdb_tasks
            ),
            read_database=ReadDatabaseStep(repositories=parts.database_fields),
            read_database_after_pivot=read_database_after_pivot,
            read_crdb=ReadCrdbStep(crdbs=parts.crdbs),
            read_crdb_after_pivot=ReadCrdbAfterPivotStep(crdbs=parts.crdbs),
            permissions_steps=parts.permissions_steps,
        )
        self.database_settings_update: SingleSiteDatabaseSettingsUpdate = starters.of(
            name=OperationName.DATABASE_SETTINGS_UPDATE,
            kind=SingleSiteSettingsUpdate(
                clusters=parts.clusters,
                size_limits=size_limits,
                database_defaults=database_defaults,
                tree_check=parts.database_tree_check,
                settings_check=DatabaseSettingsCheck(database_fields=parts.database_fields),
                planner=single_site_planner,
            ),
        )
        self.crdb_settings_update: ActiveActiveDatabaseSettingsUpdate = starters.of(
            name=OperationName.CRDB_SETTINGS_UPDATE,
            kind=ActiveActiveSettingsUpdate(
                clusters=parts.clusters,
                size_limits=size_limits,
                database_defaults=database_defaults,
                tree_check=parts.crdb_tree_check,
                settings_check=CrdbSettingsCheck(crdbs=parts.crdbs, database_fields=parts.database_fields),
                planner=active_active_planner,
            ),
        )
        self.database_password_update: SingleSiteDatabasePasswordUpdate = starters.of(
            name=OperationName.DATABASE_DEFAULT_USER_UPDATE,
            kind=SingleSitePasswordUpdate(
                clusters=parts.clusters,
                tree_check=parts.database_tree_check,
                password_rules=password_rules,
                planner=password_planner,
            ),
        )
        self.crdb_password_update: CrdbPasswordUpdate = starters.of(
            name=OperationName.CRDB_DEFAULT_USER_UPDATE,
            kind=ActiveActivePasswordUpdate(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                password_rules=password_rules,
                planner=active_active_planner,
            ),
        )
