from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.config.defaults.naming_settings import NamingSettings
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.redis_names import DATABASE_NAME_LIMIT
from redis_enterprise_services.creation.active_active_creation import (
    ActiveActiveCreation,
    ActiveActiveDatabaseCreation,
)
from redis_enterprise_services.creation.single_site_creation import (
    SingleSiteCreation,
    SingleSiteDatabaseCreation,
)
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.models.name_limit import NameLimit
from redis_enterprise_services.planning.creation.active_active_creation_planner import (
    ActiveActiveCreationPlanner,
)
from redis_enterprise_services.planning.creation.request_rules import SpecRules
from redis_enterprise_services.planning.creation.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.user_resources import UserResourceNaming


class CreationWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        database_defaults: DatabaseDefaults = DatabaseDefaults(settings=DatabaseDefaultsSettings.load())
        spec_rules: SpecRules = spec_rules_of(
            resource_naming=parts.resource_naming, limits=parts.request_limits
        )
        self.database_creation: SingleSiteDatabaseCreation = starters.of(
            name=OperationName.DATABASE_CREATION,
            kind=SingleSiteCreation(
                spec_rules=spec_rules,
                resource_naming=parts.resource_naming,
                clusters=parts.clusters,
                database_defaults=database_defaults,
                name_availability=parts.name_availability,
                planner=SingleSiteCreationPlanner(
                    resource_naming=parts.resource_naming, steps=parts.creation_steps
                ),
            ),
        )
        self.crdb_creation: ActiveActiveDatabaseCreation = starters.of(
            name=OperationName.CRDB_CREATION,
            kind=ActiveActiveCreation(
                spec_rules=spec_rules,
                resource_naming=parts.resource_naming,
                clusters=parts.clusters,
                database_defaults=database_defaults,
                name_availability=parts.name_availability,
                planner=ActiveActiveCreationPlanner(
                    resource_naming=parts.resource_naming,
                    database_defaults=database_defaults,
                    steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                ),
            ),
        )


def spec_rules_of(*, resource_naming: UserResourceNaming, limits: RequestLimitsSettings) -> SpecRules:
    return SpecRules(
        database_name_limit=NameLimit(
            pattern=DATABASE_NAME_LIMIT.pattern, max_length=NamingSettings.load().database.max_length
        ),
        resource_naming=resource_naming,
        limits=limits,
    )
