from uuid import NAMESPACE_URL, uuid5

from redis_enterprise_services.consts.crdbs import TASK_ID_NAMESPACE
from redis_enterprise_services.consts.state_keys import DATABASE_LOCK_KEY, USER_LOCK_KEY
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree

DATABASE_STEP_KEY: str = "database"
PERMISSIONS_STEP_KEY: str = "permissions"
READ_DATABASE_STEP_KEY: str = "read-database"
CRDB_STEP_KEY: str = "crdb"
LOCAL_DATABASE_STEP_KEY: str = "local-database"
DELETE_DATABASE_STEP_KEY: str = "delete-database"
READ_CRDB_STEP_KEY: str = "read-crdb"
READ_PERMISSIONS_STEP_KEY: str = "read-permissions"
DELETE_CRDB_STEP_KEY: str = "delete-crdb"
ADD_INSTANCE_STEP_KEY: str = "add-instance"
REMOVE_INSTANCE_STEP_KEY: str = "remove-instance"
PURGE_INSTANCE_STEP_KEY: str = "purge-instance"
SETTINGS_STEP_KEY: str = "settings"
IRREVERSIBLE_SETTINGS_STEP_KEY: str = "irreversible-settings"
UPGRADE_STEP_KEY: str = "upgrade"
SITE_VALUES_STEP_KEY: str = "site-values"


def acl_step_key(*, user_name: str) -> str:
    return f"acl/{user_name}"


def role_step_key(*, user_name: str) -> str:
    return f"role/{user_name}"


def user_step_key(*, user_name: str) -> str:
    return f"user/{user_name}"


def update_acl_step_key(*, user_name: str) -> str:
    return f"update-acl/{user_name}"


def password_step_key(*, user_name: str) -> str:
    return f"password/{user_name}"


def delete_step_key(*, resource_type: ClusterResourceKind, user_name: str) -> str:
    return f"delete-{resource_type.value}/{user_name}"


def lock_keys(
    *,
    clusters: list[ConfiguredCluster],
    database_name: str,
    user_names: list[str],
) -> list[str]:
    return [
        key
        for cluster in clusters
        for key in cluster_lock_keys(cluster=cluster, database_name=database_name, user_names=user_names)
    ]


def cluster_lock_keys(*, cluster: ConfiguredCluster, database_name: str, user_names: list[str]) -> list[str]:
    database_key: str = DATABASE_LOCK_KEY.format(api_url=cluster.api_url, name=database_name)
    user_keys: list[str] = [
        USER_LOCK_KEY.format(api_url=cluster.api_url, name=user_name) for user_name in user_names
    ]
    return [database_key, *user_keys]


def crdb_task_id(*, saga_id: str, step_key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{TASK_ID_NAMESPACE}/{saga_id}/{step_key}"))


def locked_user_names(*, trees: list[DatabaseTree], user_names: list[str]) -> list[str]:
    held_names: list[str] = [user.user_name for tree in trees for user in tree.permissions]
    return list(dict.fromkeys([*held_names, *user_names]))
