from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
)
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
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
        users_rules: DesiredUsersRules = DesiredUsersRules(resource_naming=parts.resource_naming)
        site_planner: SingleSitePermissionsPlanner = SingleSitePermissionsPlanner(
            resource_naming=parts.resource_naming,
            creation_steps=parts.creation_steps,
            permissions_steps=self._permissions_steps(parts=parts),
            deletion_planner=parts.single_site_deletion_planner,
        )
        self.database_permissions_update: SingleSiteDatabasePermissionsUpdate = starters.of(
            kind=SingleSitePermissionsUpdate(
                clusters=parts.clusters,
                users_rules=users_rules,
                tree_check=parts.database_tree_check,
                name_availability=parts.name_availability,
                resource_naming=parts.resource_naming,
                planner=site_planner,
            )
        )
        self.crdb_permissions_update: ActiveActiveDatabasePermissionsUpdate = starters.of(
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
            )
        )

    @staticmethod
    def _permissions_steps(*, parts: CommandParts) -> PermissionsSteps:
        return PermissionsSteps(
            update_acl=UpdateAclStep(
                resource_kind=parts.resource_kinds.acl,
                action_waiter=parts.polling_action_waiter,
                clusters=parts.cluster_resources,
            ),
            read_permissions=ReadPermissionsStep(
                reader=PermissionReader(
                    users=parts.resource_kinds.user,
                    roles=parts.resource_kinds.role,
                    acls=parts.resource_kinds.acl,
                ),
                clusters=parts.cluster_resources,
            ),
            set_password=SetUserPasswordStep(
                resource_kind=parts.resource_kinds.user,
                action_waiter=parts.polling_action_waiter,
                clusters=parts.cluster_resources,
            ),
        )
