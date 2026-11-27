from pydantic import BaseModel, ConfigDict


class ResourceApi(BaseModel):
    model_config = ConfigDict(frozen=True)

    collection_path: str
    item_path: str
    unreturned_fields: frozenset[str] = frozenset()
    secret_fields: frozenset[str] = frozenset()
    list_fields: list[str] = []


ACL_API: ResourceApi = ResourceApi(collection_path="/v1/redis_acls", item_path="/v1/redis_acls/{uid}")
ROLE_API: ResourceApi = ResourceApi(collection_path="/v1/roles", item_path="/v1/roles/{uid}")
USER_API: ResourceApi = ResourceApi(
    collection_path="/v1/users", item_path="/v1/users/{uid}", unreturned_fields=frozenset({"password"})
)
DATABASE_API: ResourceApi = ResourceApi(
    collection_path="/v1/bdbs",
    item_path="/v1/bdbs/{uid}",
    secret_fields=frozenset(
        {"authentication_redis_pass", "authentication_admin_pass", "authentication_sasl_pass"}
    ),
)
