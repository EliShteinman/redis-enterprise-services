from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.non_empty import NonEmptyList
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
)


class ReadDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    uid: int
    name: str
    memory_size: int
    endpoints: NonEmptyList[DatabaseEndpointResult]


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    read_database: ReadDatabase,
    settings: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=DatabaseAccessResult(endpoints=read_database.endpoints),
        db=ClusterDatabaseResult(db_uid=read_database.uid, settings=settings, permissions=permissions),
    )


def stored_settings(*, database_fields: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {name: database_fields[name] for name in NewDatabase.model_fields}
