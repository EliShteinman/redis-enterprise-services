from redis_enterprise_services.configured_cluster import ConfiguredCluster

DATABASE_STEP_KEY: str = "database"
PERMISSIONS_STEP_KEY: str = "permissions"
READ_DATABASE_STEP_KEY: str = "read-database"
DATABASE_LOCK_SEGMENT: str = "database"
USER_LOCK_SEGMENT: str = "user"


def acl_step_key(*, user_name: str) -> str:
    return f"acl/{user_name}"


def role_step_key(*, user_name: str) -> str:
    return f"role/{user_name}"


def user_step_key(*, user_name: str) -> str:
    return f"user/{user_name}"


def lock_keys(*, clusters: list[ConfiguredCluster], database_name: str, user_names: list[str]) -> list[str]:
    return [
        key
        for cluster in clusters
        for key in [
            f"{cluster.api_url}/{DATABASE_LOCK_SEGMENT}/{database_name}",
            *(f"{cluster.api_url}/{USER_LOCK_SEGMENT}/{user_name}" for user_name in user_names),
        ]
    ]
