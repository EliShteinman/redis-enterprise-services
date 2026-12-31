from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate


def added_user_resources(
    *, update: SiteUpdate, user_name: str, resource_naming: UserResourceNaming
) -> UserResources:
    return user_resources(
        resource_naming=resource_naming,
        database_name=update.tree.name,
        user_name=user_name,
        keys=update.site.keys,
    )
