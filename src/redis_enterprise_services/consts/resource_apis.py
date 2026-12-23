from redis_enterprise_services.models.resource_api import ResourceApi

ACL_API: ResourceApi = ResourceApi(collection_path="/v1/redis_acls", item_path="/v1/redis_acls/{uid}")
USER_API: ResourceApi = ResourceApi(collection_path="/v1/users", item_path="/v1/users/{uid}")
ROLE_API: ResourceApi = ResourceApi(collection_path="/v1/roles", item_path="/v1/roles/{uid}")
DATABASE_API: ResourceApi = ResourceApi(
    collection_path="/v1/bdbs",
    item_path="/v1/bdbs/{uid}",
    list_fields=("uid", "name", "roles_permissions"),
)
CLUSTER_DATABASE_UPGRADE_PATH: str = "/v1/bdbs/{uid}/upgrade"

ROLE_DATABASE_RESOURCE_TYPE: str = "db"
