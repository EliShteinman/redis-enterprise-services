import logging
from operator import is_not_none
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.cluster.whole_database import WholeDatabase
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings
from redis_enterprise_services.operations.errors.public_errors import public_code_of
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
    AnyDatabaseResult,
    CrdbResult,
)
from redis_enterprise_services.operations.results.crdb_database_config_result import CrdbDatabaseConfigResult
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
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
from redis_enterprise_services.urls.url_format import is_same_url

logger: logging.Logger = logging.getLogger(name=__name__)


def created_database_result(
    *,
    cluster: ConfiguredCluster,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    return database_result(
        cluster=cluster,
        database_fields=read_database_fields(record=record),
        permissions=created_permissions(record=record, spec=spec, resource_naming=resource_naming),
    )


def read_database_fields(*, record: SagaRecord) -> DatabaseFields:
    return record.result_of(key=READ_DATABASE_STEP_KEY, result_type=DatabaseFieldsSnapshot).values


def database_result(
    *,
    cluster: ConfiguredCluster,
    database_fields: DatabaseFields,
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read_database: WholeDatabase = whole_database(fields=database_fields)
    return DatabaseResult(
        kind="single_site",
        name=read_database.name,
        memory_size=read_database.memory_size,
        cluster=database_cluster_result(
            cluster=cluster,
            read_database=read_database,
            permissions=permissions,
        ),
    )


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming
) -> list[DatabasePermissionResult]:
    return [
        created_permission(
            record=record,
            user=user,
            resources=user_resources(
                resource_naming=resource_naming, database_name=spec.database.name, user_name=user.name
            ),
        )
        for user in spec.users
    ]


def whole_database(*, fields: DatabaseFields) -> WholeDatabase:
    return WholeDatabase.model_validate(obj=fields.model_dump())


def database_cluster_result(
    *,
    cluster: ConfiguredCluster,
    read_database: WholeDatabase,
    permissions: list[DatabasePermissionResult],
) -> DatabaseClusterResult:
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=database_access(database=read_database),
        db=ClusterDatabaseResult(
            db_uid=read_database.uid,
            settings=stored_settings(database=read_database),
            permissions=permissions,
        ),
    )


def database_access(*, database: WholeDatabase) -> DatabaseAccessResult:
    return DatabaseAccessResult(
        endpoints=[
            DatabaseEndpointResult(dns_name=endpoint.dns_name, port=endpoint.port, addr=endpoint.addr)
            for endpoint in database.endpoints
        ]
    )


def stored_settings(*, database: WholeDatabase) -> StoredDatabaseSettings:
    return StoredDatabaseSettings.model_validate(obj=database.model_dump())


def created_permission(
    *, record: SagaRecord, user: DatabaseUserSpec, resources: UserResources
) -> DatabasePermissionResult:
    created_user: CreatedResource = created_resource(record=record, step_key=resources.user.step_key)
    created_acl: CreatedResource[StoredAcl] = record.result_of(
        key=resources.acl.step_key, result_type=CreatedResource[StoredAcl]
    )
    created_role: CreatedResource = created_resource(record=record, step_key=resources.role.step_key)
    return DatabasePermissionResult(
        user_uid=created_user.uid,
        user_name=created_user.name,
        user_password=user.password,
        acl_uid=created_acl.uid,
        acl_rule=acl_rule_of(created_acl=created_acl),
        role_uid=created_role.uid,
        role_name=created_role.name,
    )


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return record.result_of(key=step_key, result_type=CreatedResource)


def acl_rule_of(*, created_acl: CreatedResource[StoredAcl]) -> str:
    return NewAcl.model_validate(obj=created_acl.fields.model_dump()).acl


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None


class SiteDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    database_fields: DatabaseFields
    permissions: list[DatabasePermissionResult]


def created_active_active_result(
    *,
    clusters: list[ConfiguredCluster],
    spec: ActiveActiveSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> ActiveActiveDatabaseResult:
    return active_active_result(
        guid=UUID(created_crdb_guid(record=record)),
        crdb=record.result_of(key=READ_CRDB_STEP_KEY, result_type=CrdbConfigSnapshot),
        sites=[
            SiteDatabase(
                cluster=cluster,
                database_fields=database_read_on(cluster=cluster, record=record),
                permissions=created_site_permissions(
                    record=record, spec=spec, resource_naming=resource_naming, cluster=cluster
                ),
            )
            for cluster in clusters
        ],
    )


def active_active_result(
    *, guid: UUID, crdb: CrdbConfigSnapshot, sites: list[SiteDatabase]
) -> ActiveActiveDatabaseResult:
    first_site_database: WholeDatabase = whole_database(fields=sites[0].database_fields)
    return ActiveActiveDatabaseResult(
        kind="active_active",
        name=first_site_database.name,
        memory_size=first_site_database.memory_size,
        crdb=crdb_result(guid=guid, crdb=crdb),
        clusters=[active_active_cluster_result(site=site, instances=crdb.instances) for site in sites],
    )


def crdb_result(*, guid: UUID, crdb: CrdbConfigSnapshot) -> CrdbResult:
    return CrdbResult(
        guid=guid,
        causal_consistency=crdb.causal_consistency,
        encryption=crdb.encryption,
        featureset_version=crdb.featureset_version,
        protocol_version=crdb.protocol_version,
        default_db_config=CrdbDatabaseConfigResult.model_validate(obj=crdb.default_db_config.model_dump()),
    )


def active_active_cluster_result(
    *, site: SiteDatabase, instances: list[CrdbInstanceSettings]
) -> ActiveActiveClusterResult:
    instance: CrdbInstanceSettings = crdb_instance_of_cluster(cluster=site.cluster, instances=instances)
    return ActiveActiveClusterResult(
        **database_cluster_result(
            cluster=site.cluster,
            read_database=whole_database(fields=site.database_fields),
            permissions=site.permissions,
        ).model_dump(),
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
                resource_naming=resource_naming,
                database_name=spec.database.name,
                user_name=user.name,
                cluster_fqdn=cluster.fqdn,
            ),
        )
        for user in spec.users
    ]


def database_read_on(*, cluster: ConfiguredCluster, record: SagaRecord) -> DatabaseFields:
    read_step_key: str = on_site(cluster_fqdn=cluster.fqdn, step_key=READ_DATABASE_STEP_KEY)
    return record.result_of(key=read_step_key, result_type=DatabaseFieldsSnapshot).values


def crdb_instance_of_cluster(
    *, cluster: ConfiguredCluster, instances: list[CrdbInstanceSettings]
) -> CrdbInstanceSettings:
    for instance in instances:
        if is_same_url(url=instance.cluster_url, other_url=cluster.api_url):
            return instance
    raise IncompleteClusterObjectError(message=f"the CRDB has no instance on cluster {cluster.api_url}")


def created_crdb_guid(*, record: SagaRecord) -> str:
    return record.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb).guid


def created_crdb_guid_or_none(*, record: SagaRecord, planned: PlannedResource) -> UUID | None:
    if planned.uid_step_key != CRDB_STEP_KEY:
        return None
    guid: str | None = created_crdb_guid_unless_missing(record=record)
    return crdb_guid_unless_malformed(guid=guid) if is_not_none(guid) else None


def created_crdb_guid_unless_missing(*, record: SagaRecord) -> str | None:
    try:
        return created_crdb_guid(record=record)
    except ValidationError:
        return None


def crdb_guid_unless_malformed(*, guid: str) -> UUID | None:
    try:
        return UUID(guid)
    except ValueError:
        logger.warning(msg=f"step {CRDB_STEP_KEY} holds {guid!r}, which is not a CRDB guid")
        return None


def succeeded_creation(*, trace_id: str, database: AnyDatabaseResult) -> Operation:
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
    return f"{public_code_of(internal_code=error.code)}: {error.message}" if error else None
