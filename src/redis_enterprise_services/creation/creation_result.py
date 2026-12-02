import logging
from uuid import UUID

from pydantic import JsonValue, ValidationError

from redis_enterprise_services.consts.cluster_api import MEMORY_SIZE_FIELD, NAME_FIELD
from redis_enterprise_services.consts.databases import DATABASE_ENDPOINTS_FIELD
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.errors.public_errors import public_code_of
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    on_site,
)
from redis_enterprise_services.planning.planned import (
    PlannedResource,
    UserResourceNaming,
    UserResources,
    site_user_resources,
    user_resources,
)
from redis_enterprise_services.planning.spec.database_spec import (
    ActiveActiveSpec,
    DatabaseSpec,
    DatabaseUserSpec,
)
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord
from redis_enterprise_services.steps.crdb.create_crdb import CreatedCrdb
from redis_enterprise_services.steps.crdb.read_crdb import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.urls.url_format import is_same_url

logger: logging.Logger = logging.getLogger(name=__name__)


def created_database_result(
    *,
    cluster: ConfiguredCluster,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    database: dict[str, JsonValue] = DatabaseFieldsSnapshot.model_validate(
        obj=record.step(key=READ_DATABASE_STEP_KEY).result
    ).values
    return DatabaseResult.model_validate(
        obj={
            "kind": DatabaseKind.SINGLE_SITE,
            "name": database[NAME_FIELD],
            "memory_size": database[MEMORY_SIZE_FIELD],
            "cluster": database_cluster_result(
                cluster=cluster,
                database=database,
                permissions=created_permissions(record=record, spec=spec, resource_naming=resource_naming),
            ),
        }
    )


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming
) -> list[DatabasePermissionResult]:
    return [
        created_permission(
            record=record,
            user=user,
            resources=user_resources(
                naming=resource_naming, database_name=spec.database.name, user_name=user.name
            ),
        )
        for user in spec.users
    ]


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


def created_permission(
    *, record: SagaRecord, user: DatabaseUserSpec, resources: UserResources
) -> DatabasePermissionResult:
    created_user: CreatedResource = created_resource(record=record, step_key=resources.user.step_key)
    created_acl: CreatedResource = created_resource(record=record, step_key=resources.acl.step_key)
    created_role: CreatedResource = created_resource(record=record, step_key=resources.role.step_key)
    return DatabasePermissionResult(
        user_uid=created_user.uid,
        user_name=created_user.name,
        user_password=user.password,
        acl_uid=created_acl.uid,
        acl_rule=NewAcl.model_validate(obj=created_acl.fields).acl,
        role_uid=created_role.uid,
        role_name=created_role.name,
    )


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return CreatedResource.model_validate(obj=record.step(key=step_key).result)


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None


def created_active_active_result(
    *,
    clusters: list[ConfiguredCluster],
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> ActiveActiveDatabaseResult:
    crdb: CrdbConfigSnapshot = CrdbConfigSnapshot.model_validate(
        obj=record.step(key=READ_CRDB_STEP_KEY).result
    )
    databases: list[dict[str, JsonValue]] = [
        database_read_on(cluster=cluster, record=record) for cluster in clusters
    ]
    return ActiveActiveDatabaseResult.model_validate(
        obj={
            "kind": DatabaseKind.ACTIVE_ACTIVE,
            "name": databases[0][NAME_FIELD],
            "memory_size": databases[0][MEMORY_SIZE_FIELD],
            "crdb": {
                "guid": created_crdb_guid(record=record),
                "causal_consistency": crdb.causal_consistency,
                "encryption": crdb.encryption,
                "featureset_version": crdb.featureset_version,
                "protocol_version": crdb.protocol_version,
                "default_db_config": crdb.default_db_config,
            },
            "clusters": [
                active_active_cluster_result(
                    cluster=cluster,
                    database=database,
                    permissions=created_site_permissions(
                        record=record, spec=spec, resource_naming=resource_naming, cluster=cluster
                    ),
                    instance=crdb_instance_of_cluster(cluster=cluster, instances=crdb.instances),
                )
                for cluster, database in zip(clusters, databases, strict=True)
            ],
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


def created_site_permissions(
    *,
    record: SagaRecord,
    spec: ActiveActiveSpec,
    resource_naming: UserResourceNaming,
    cluster: ConfiguredCluster,
) -> list[DatabasePermissionResult]:
    return [
        created_permission(
            record=record,
            user=user,
            resources=site_user_resources(
                naming=resource_naming,
                database_name=spec.database.name,
                user_name=user.name,
                cluster_fqdn=cluster.fqdn,
            ),
        )
        for user in spec.users
    ]


def database_read_on(*, cluster: ConfiguredCluster, record: SagaRecord) -> dict[str, JsonValue]:
    read_step_key: str = on_site(cluster_fqdn=cluster.fqdn, step_key=READ_DATABASE_STEP_KEY)
    return DatabaseFieldsSnapshot.model_validate(obj=record.step(key=read_step_key).result).values


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")


def created_crdb_guid(*, record: SagaRecord) -> str:
    return CreatedCrdb.model_validate(obj=record.step(key=CRDB_STEP_KEY).result).guid


def created_crdb_guid_or_none(*, record: SagaRecord, planned: PlannedResource) -> UUID | None:
    if planned.uid_step_key != CRDB_STEP_KEY:
        return None
    try:
        guid: str = created_crdb_guid(record=record)
    except ValidationError:
        return None
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None


def succeeded_creation(*, trace_id: str, database: DatabaseResult | ActiveActiveDatabaseResult) -> Operation:
    return Operation(trace_id=trace_id, status=OperationStatus.SUCCEEDED, database=database)


def remaining_resources(
    *, planned_by_step_key: dict[str, PlannedResource], record: SagaRecord
) -> list[RemainingResource]:
    return [
        remaining_resource(planned=planned_by_step_key[step.key], record=record, step=step)
        for step in record.not_rolled_back_steps()
        if step.key in planned_by_step_key
    ]


def remaining_resource(
    *, planned: PlannedResource, record: SagaRecord, step: StepRecord
) -> RemainingResource:
    return RemainingResource(
        cluster_url=planned.cluster.api_url,
        resource_type=planned.resource_type,
        name=planned.name,
        uid=created_uid_or_none(record=record, step_key=planned.uid_step_key),
        crdb_guid=created_crdb_guid_or_none(record=record, planned=planned),
        last_error=public_code_and_message(error=step.last_error()),
    )


def public_code_and_message(*, error: StepError | None) -> str | None:
    if error is None:
        return None
    return f"{public_code_of(internal_code=error.code)}: {error.message}"
