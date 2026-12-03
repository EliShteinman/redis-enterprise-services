from pydantic import JsonValue, ValidationError

from redis_enterprise_services.consts.databases import DATABASE_ENDPOINTS_FIELD
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    CrdbResult,
)
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabasePermissionResult,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.steps.crdb.read_crdb import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.urls.url_format import is_same_url


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    database: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=DatabaseAccessResult.model_validate(obj={"endpoints": database[DATABASE_ENDPOINTS_FIELD]}),
        db=ClusterDatabaseResult(
            db_uid=NamedResource.model_validate(obj=database).uid,
            settings={name: database[name] for name in NewDatabase.model_fields},
            permissions=permissions,
        ),
    )


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return CreatedResource.model_validate(obj=record.step(key=step_key).result)


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None


def crdb_result(*, guid: str, crdb: CrdbConfigSnapshot) -> CrdbResult:
    return CrdbResult.model_validate(
        obj={
            "guid": guid,
            "causal_consistency": crdb.causal_consistency,
            "encryption": crdb.encryption,
            "featureset_version": crdb.featureset_version,
            "protocol_version": crdb.protocol_version,
            "default_db_config": crdb.default_db_config,
        }
    )


def active_active_cluster_result(
    *,
    cluster: ConfiguredCluster,
    database: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
    instance: CrdbInstanceSettings,
) -> ActiveActiveClusterResult:
    return ActiveActiveClusterResult(
        **database_cluster_result(cluster=cluster, database=database, permissions=permissions).model_dump(),
        instance_id=instance.id,
        compression=instance.compression,
    )


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")
