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
from redis_enterprise_services.planning.keys import (
    READ_DATABASE_STEP_KEY,
)
from redis_enterprise_services.planning.planned import (
    UserResourceNaming,
    UserResources,
    resources_of_users,
)
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS, SiteKeys
from redis_enterprise_services.planning.spec.database_spec import (
    DatabaseSpec,
    DatabaseUserSpec,
)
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
        database_fields=read_database_fields(record=record),
        permissions=created_permissions(
            record=record, spec=spec, resource_naming=resource_naming, keys=SINGLE_SITE_KEYS
        ),
    )


def read_database_fields(*, record: SagaRecord) -> dict[str, JsonValue]:
    return record.result_of(key=READ_DATABASE_STEP_KEY, result_type=DatabaseFieldsSnapshot).values


def database_result(
    *,
    cluster: ConfiguredCluster,
    database_fields: dict[str, JsonValue],
    permissions: list[DatabasePermissionResult],
) -> DatabaseResult:
    read_database: ReadDatabase = ReadDatabase.model_validate(obj=database_fields)
    return DatabaseResult(
        kind="single_site",
        name=read_database.name,
        memory_size=read_database.memory_size,
        cluster=database_cluster_result(
            cluster=cluster,
            read_database=read_database,
            settings=stored_settings(database_fields=database_fields),
            permissions=permissions,
        ),
    )


def created_permissions(
    *, record: SagaRecord, spec: DatabaseSpec, resource_naming: UserResourceNaming, keys: SiteKeys
) -> list[DatabasePermissionResult]:
    return [
        created_permission(
            record=record,
            user=user,
            resources=resources,
        )
        for user, resources in zip(
            spec.users,
            resources_of_users(resource_naming=resource_naming, spec=spec, keys=keys),
            strict=True,
        )
    ]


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
    return record.result_of(key=step_key, result_type=CreatedResource)


def acl_rule_of(*, created_acl: CreatedResource) -> str:
    return NewAcl.model_validate(obj=created_acl.fields).acl


def created_uid_or_none(*, record: SagaRecord, step_key: str) -> int | None:
    try:
        return created_resource(record=record, step_key=step_key).uid
    except ValidationError:
        return None
