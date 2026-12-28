from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import PERMISSIONS_STEP_KEY, password_step_key
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate, update_acl_key
from redis_enterprise_services.planning.user_resources import (
    UserResourceNaming,
    UserResources,
    user_resources,
)


def reversible_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedResource]:
    return [
        *added_user_changes(update=update, resource_naming=resource_naming),
        *kept_acl_changes(update=update, resource_naming=resource_naming),
    ]


def added_user_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=resource.step_key,
            cluster_url=update.site.cluster.api_url,
            resource_type=resource.kind,
            name=resource.name,
            uid_step_key=resource.step_key,
        )
        for user in update.diff.added
        for resource in added_user_resources(
            update=update, user_name=user.name, resource_naming=resource_naming
        ).in_creation_order
    ]


def kept_acl_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=update_acl_key(update=update, user_name=user.held.user_name),
            cluster_url=update.site.cluster.api_url,
            resource_type=ClusterResourceKind.ACL,
            name=resource_naming.acl_name(database_name=update.tree.name, user_name=user.held.user_name),
            uid=user.held.acl_uid,
        )
        for user in update.diff.kept
    ]


def new_acl_rules(*, update: SiteUpdate) -> dict[str, str]:
    return {
        update_acl_key(update=update, user_name=user.held.user_name): user.desired.acl_rule
        for user in update.diff.kept
    }


def password_changes(*, update: SiteUpdate) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=update.site.keys.of(step_key=password_step_key(user_name=new.held.user_name)),
            cluster_url=update.site.cluster.api_url,
            resource_type=ClusterResourceKind.USER,
            name=new.held.user_name,
            uid=new.held.user_uid,
        )
        for new in update.diff.new_passwords
    ]


def role_permissions_change(*, update: SiteUpdate) -> list[PlannedResource]:
    if not update.diff.changes_the_role_permissions:
        return []
    return [
        PlannedResource(
            step_key=PERMISSIONS_STEP_KEY,
            cluster_url=update.site.cluster.api_url,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=update.tree.name,
            uid=update.tree.db_uid,
        )
    ]


def added_user_resources(
    *, update: SiteUpdate, user_name: str, resource_naming: UserResourceNaming
) -> UserResources:
    return user_resources(
        resource_naming=resource_naming,
        database_name=update.tree.name,
        user_name=user_name,
        keys=update.site.keys,
    )
