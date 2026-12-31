from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.update.permissions.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
)
from redis_enterprise_services.planning.update.permissions.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
    ActiveActivePermissionsUpdate,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
    SingleSitePermissionsUpdate,
)


class PermissionsUpdateWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        users_rules: DesiredUsersRules = DesiredUsersRules(
            resource_naming=parts.resource_naming, limits=parts.request_limits
        )
        site_planner: SingleSitePermissionsPlanner = SingleSitePermissionsPlanner(
            resource_naming=parts.resource_naming,
            creation_steps=parts.creation_steps,
            permissions_steps=parts.permissions_steps,
            deletion_planner=parts.single_site_deletion_planner,
        )
        self.database_permissions_update: SingleSiteDatabasePermissionsUpdate = starters.of(
            name=OperationName.DATABASE_PERMISSIONS_UPDATE,
            kind=SingleSitePermissionsUpdate(
                clusters=parts.clusters,
                users_rules=users_rules,
                tree_check=parts.database_tree_check,
                name_availability=parts.name_availability,
                resource_naming=parts.resource_naming,
                planner=site_planner,
            ),
        )
        self.crdb_permissions_update: ActiveActiveDatabasePermissionsUpdate = starters.of(
            name=OperationName.CRDB_PERMISSIONS_UPDATE,
            kind=ActiveActivePermissionsUpdate(
                clusters=parts.clusters,
                users_rules=users_rules,
                tree_check=parts.crdb_tree_check,
                name_availability=parts.name_availability,
                resource_naming=parts.resource_naming,
                site_planner=site_planner,
                planner=ActiveActivePermissionsPlanner(
                    site_planner=site_planner, active_active_steps=parts.active_active_steps
                ),
            ),
        )
