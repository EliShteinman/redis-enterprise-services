from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster


def database_to_create_on(*, cluster: ConfiguredCluster, database: NewDatabase) -> DatabaseToCreate:
    return DatabaseToCreate(
        **database.model_dump(), default_user_password=cluster.default_user_password.get_secret_value()
    )
