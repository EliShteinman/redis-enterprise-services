from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError

from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.non_empty import NonEmptyList
from redis_enterprise_services.operations.results.database_result import (
    ClusterDatabaseResult,
    DatabaseAccessResult,
    DatabaseClusterResult,
    DatabaseEndpointResult,
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY
from redis_enterprise_services.planning.planned import UserResourceNaming, UserResources, user_resources
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


class ReadDatabase(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    uid: int
    name: str
    memory_size: int
    endpoints: NonEmptyList[DatabaseEndpointResult]


def created_database_result(
    *,
    cluster: ConfiguredCluster,
    spec: DatabaseSpec,
    record: SagaRecord,
    resource_naming: UserResourceNaming,
) -> DatabaseResult:
    return database_result(
        cluster=cluster,
        database=DatabaseFieldsSnapshot.model_validate(
            obj=record.step(key=READ_DATABASE_STEP_KEY).result
        ).values,
        permissions=created_permissions(record=record, spec=spec, resource_naming=resource_naming),
    )


def database_result(
    *,
    cluster: ConfiguredCluster,
    database: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read: ReadDatabase = ReadDatabase.model_validate(obj=database)
    return DatabaseResult(
        kind="single_site",
        name=read.name,
        memory_size=read.memory_size,
        cluster=database_cluster_result(cluster=cluster, database=database, permissions=permissions),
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
    read: ReadDatabase = ReadDatabase.model_validate(obj=database)
    return DatabaseClusterResult(
        cluster=cluster.fqdn,
        cluster_url=cluster.api_url,
        network=cluster.network,
        site=cluster.site,
        environment=cluster.environment,
        access=DatabaseAccessResult(endpoints=read.endpoints),
        db=ClusterDatabaseResult(
            db_uid=read.uid,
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
        acl_rule=acl_rule_of(created_acl=created_acl),
        role_uid=created_role.uid,
        role_name=created_role.name,
    )


def created_resource(*, record: SagaRecord, step_key: str) -> CreatedResource:
    return CreatedResource.model_validate(obj=record.step(key=step_key).result)


def acl_rule_of(*, created_acl: CreatedResource) -> str:
    return NewAcl.model_validate(obj=created_acl.fields).acl


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None
