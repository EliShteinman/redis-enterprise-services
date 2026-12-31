from redis_enterprise_services.deletion.prepared_crdb_deletion import PreparedCrdbDeletion
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.steps.crdb.delete_crdb import DeletedCrdb


def deleted_crdb_and_its_databases(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb
) -> list[DeletedObject]:
    return [
        deleted_crdb(prepared=prepared, crdb=crdb),
        *deleted_databases_of_the_crdb(prepared=prepared, crdb=crdb),
    ]


def deleted_crdb(*, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb) -> DeletedObject:
    return DeletedObject(
        cluster_url=prepared.sites.coordinator.cluster.api_url,
        resource_type=ClusterResourceKind.CRDB,
        uid=None,
        crdb_guid=prepared.tree.crdb_guid,
        name=crdb.name,
        already_gone=crdb.already_gone,
    )


def deleted_databases_of_the_crdb(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb
) -> list[DeletedObject]:
    return [
        DeletedObject(
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=placed.tree.db_uid,
            name=crdb.name,
            already_gone=crdb.already_gone,
        )
        for placed in prepared.placed_sites
    ]


def remaining_local_databases(
    *, prepared: PreparedCrdbDeletion, crdb: DeletedCrdb, last_error: str | None
) -> list[RemainingResource]:
    return [
        RemainingResource(
            cluster_url=local.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=prepared.tree.name,
            uid=local.db_uid,
            last_error=last_error,
        )
        for local in crdb.local_databases_not_known_gone
    ]


def remaining_crdb_and_its_databases(
    *, prepared: PreparedCrdbDeletion, last_error: str | None
) -> list[RemainingResource]:
    return [
        crdb_not_deleted(prepared=prepared, last_error=last_error),
        *databases_of_the_crdb_not_deleted(prepared=prepared),
    ]


def crdb_not_deleted(*, prepared: PreparedCrdbDeletion, last_error: str | None) -> RemainingResource:
    return RemainingResource(
        cluster_url=prepared.sites.coordinator.cluster.api_url,
        resource_type=ClusterResourceKind.CRDB,
        name=prepared.tree.name,
        uid=None,
        crdb_guid=prepared.tree.crdb_guid,
        last_error=last_error,
    )


def databases_of_the_crdb_not_deleted(*, prepared: PreparedCrdbDeletion) -> list[RemainingResource]:
    return [
        RemainingResource(
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=prepared.tree.name,
            uid=placed.tree.db_uid,
            last_error=None,
        )
        for placed in prepared.placed_sites
    ]
