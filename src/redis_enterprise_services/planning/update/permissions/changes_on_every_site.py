from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.keys import PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.update.permissions.permissions_changes import (
    password_changes,
    reversible_changes,
)
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate
from redis_enterprise_services.planning.update.planned_change import PlannedChange


def password_changes_on_every_site(*, updates: list[SiteUpdate]) -> list[PlannedChange]:
    return [change for update in updates for change in password_changes(update=update)]


def reversible_changes_on_every_site(
    *, updates: list[SiteUpdate], resource_naming: UserResourceNaming
) -> list[PlannedChange]:
    return [
        change
        for update in updates
        for change in reversible_changes(update=update, resource_naming=resource_naming)
    ]


def crdb_role_permissions_change(
    *, coordinator: ConfiguredCluster, tree: CrdbTree, updates: list[SiteUpdate]
) -> list[PlannedChange]:
    if not any(update.diff.changes_the_role_permissions for update in updates):
        return []
    return [
        PlannedChange(
            step_key=PERMISSIONS_STEP_KEY,
            cluster=coordinator,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=tree.name,
            uid=None,
            crdb_guid=tree.crdb_guid,
        )
    ]
