from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    password_step_key,
    update_acl_step_key,
)
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate
from redis_enterprise_services.planning.update.planned_change import PlannedChange


def reversible_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedChange]:
    return [
        *added_user_changes(update=update, resource_naming=resource_naming),
        *kept_acl_changes(update=update, resource_naming=resource_naming),
    ]


def added_user_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedChange]:
    return [
        PlannedChange(
            step_key=resource.step_key,
            cluster=update.site.cluster,
            resource_type=resource.kind,
            name=resource.name,
            uid=None,
        )
        for user in update.diff.added
        for resource in added_user_resources(
            update=update, user_name=user.name, resource_naming=resource_naming
        ).in_creation_order
    ]


def kept_acl_changes(*, update: SiteUpdate, resource_naming: UserResourceNaming) -> list[PlannedChange]:
    return [
        PlannedChange(
            step_key=update.site.keys.of(step_key=update_acl_step_key(user_name=user.held.user_name)),
            cluster=update.site.cluster,
            resource_type=ClusterResourceKind.ACL,
            name=resource_naming.acl_name(database_name=update.tree.name, user_name=user.held.user_name),
            uid=user.held.acl_uid,
            new_acl_rule=user.desired.acl_rule,
        )
        for user in update.diff.kept
    ]


def password_changes(*, update: SiteUpdate) -> list[PlannedChange]:
    return [
        PlannedChange(
            step_key=update.site.keys.of(step_key=password_step_key(user_name=new.held.user_name)),
            cluster=update.site.cluster,
            resource_type=ClusterResourceKind.USER,
            name=new.held.user_name,
            uid=new.held.user_uid,
        )
        for new in update.diff.new_passwords
    ]


def role_permissions_change(*, update: SiteUpdate) -> list[PlannedChange]:
    if not update.diff.changes_the_role_permissions:
        return []
    return [
        PlannedChange(
            step_key=PERMISSIONS_STEP_KEY,
            cluster=update.site.cluster,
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
