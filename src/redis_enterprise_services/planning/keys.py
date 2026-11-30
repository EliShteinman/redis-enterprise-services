from uuid import NAMESPACE_URL, uuid5

from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster

DATABASE_STEP_KEY: str = "database"
PERMISSIONS_STEP_KEY: str = "permissions"
READ_DATABASE_STEP_KEY: str = "read-database"
CRDB_STEP_KEY: str = "crdb"
LOCAL_DATABASE_STEP_KEY: str = "local-database"
READ_CRDB_STEP_KEY: str = "read-crdb"
READ_PERMISSIONS_STEP_KEY: str = "read-permissions"
SITE_KEY_SEPARATOR: str = "/"
TASK_ID_NAMESPACE: str = "redis-enterprise-services/crdb-task"
DELETE_DATABASE_STEP_KEY: str = "delete-database"
DELETE_CRDB_STEP_KEY: str = "delete-crdb"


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


def delete_step_key(*, resource_type: ResourceType, user_name: str) -> str:
    return f"delete-{resource_type.value}/{user_name}"


def lock_keys(
    *,
    templates: LockKeyTemplates,
    clusters: list[ConfiguredCluster],
    database_name: str,
    user_names: list[str],
) -> list[str]:
    return [
        key
        for cluster in clusters
        for key in [
            templates.database.format(api_url=cluster.api_url, name=database_name),
            *(templates.user.format(api_url=cluster.api_url, name=user_name) for user_name in user_names),
        ]
    ]


def on_site(*, cluster_fqdn: str, step_key: str) -> str:
    return f"{cluster_fqdn}{SITE_KEY_SEPARATOR}{step_key}"


def crdb_task_id(*, saga_id: str, step_key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{TASK_ID_NAMESPACE}/{saga_id}/{step_key}"))
