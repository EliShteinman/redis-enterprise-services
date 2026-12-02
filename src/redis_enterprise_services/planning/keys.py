from redis_enterprise_services.consts.state_keys import DATABASE_LOCK_KEY, USER_LOCK_KEY
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster

DATABASE_STEP_KEY: str = "database"
PERMISSIONS_STEP_KEY: str = "permissions"
READ_DATABASE_STEP_KEY: str = "read-database"


def acl_step_key(*, user_name: str) -> str:
    return f"acl/{user_name}"


def role_step_key(*, user_name: str) -> str:
    return f"role/{user_name}"


def user_step_key(*, user_name: str) -> str:
    return f"user/{user_name}"


def lock_keys(
    *,
    clusters: list[ConfiguredCluster],
    database_name: str,
    user_names: list[str],
) -> list[str]:
    return [
        key
        for cluster in clusters
        for key in [
            DATABASE_LOCK_KEY.format(api_url=cluster.api_url, name=database_name),
            *(USER_LOCK_KEY.format(api_url=cluster.api_url, name=user_name) for user_name in user_names),
        ]
    ]
