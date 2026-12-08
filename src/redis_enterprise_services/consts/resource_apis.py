from redis_enterprise_services.models.resource_api import ResourceApi

ACL_API: ResourceApi = ResourceApi(collection_path="/v1/redis_acls", item_path="/v1/redis_acls/{uid}")
USER_API: ResourceApi = ResourceApi(
    collection_path="/v1/users", item_path="/v1/users/{uid}", unreturned_fields=frozenset({"password"})
)
ROLE_API: ResourceApi = ResourceApi(collection_path="/v1/roles", item_path="/v1/roles/{uid}")
DATABASE_API: ResourceApi = ResourceApi(
    collection_path="/v1/bdbs",
    item_path="/v1/bdbs/{uid}",
    list_fields=("uid", "name", "roles_permissions"),
    secret_fields=frozenset(
        {"authentication_redis_pass", "authentication_admin_pass", "authentication_sasl_pass"}
    ),
)

ROLE_DATABASE_RESOURCE_TYPE: str = "db"
