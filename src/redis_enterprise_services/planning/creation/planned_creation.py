from uuid import UUID

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY, DATABASE_STEP_KEY, PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming, resources_of_users


def planned_single_site_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, site: Site
) -> list[PlannedResource]:
    return [
        planned_database(spec=spec, cluster=site.cluster),
        *planned_users(spec=spec, resource_naming=resource_naming, site=site),
        *planned_permissions(spec=spec, cluster=site.cluster, uid_step_key=DATABASE_STEP_KEY, crdb_guid=None),
    ]


def planned_active_active_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, sites: Sites, crdb_guid: UUID | None
) -> list[PlannedResource]:
    coordinator: ConfiguredCluster = sites.coordinator.cluster
    return [
        planned_crdb(spec=spec, coordinator=coordinator, crdb_guid=crdb_guid),
        *planned_users_on_every_site(spec=spec, resource_naming=resource_naming, sites=sites),
        *planned_permissions(spec=spec, cluster=coordinator, uid_step_key=None, crdb_guid=crdb_guid),
    ]


def planned_database(*, spec: DatabaseSpec, cluster: ConfiguredCluster) -> PlannedResource:
    return PlannedResource(
        step_key=DATABASE_STEP_KEY,
        cluster_url=cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=spec.database.name,
        uid_step_key=DATABASE_STEP_KEY,
    )


def planned_crdb(
    *, spec: DatabaseSpec, coordinator: ConfiguredCluster, crdb_guid: UUID | None
) -> PlannedResource:
    return PlannedResource(
        step_key=CRDB_STEP_KEY,
        cluster_url=coordinator.api_url,
        resource_type=ClusterResourceKind.CRDB,
        name=spec.database.name,
        crdb_guid=crdb_guid,
    )


def planned_users_on_every_site(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, sites: Sites
) -> list[PlannedResource]:
    return [
        planned
        for site in sites.members
        for planned in planned_users(spec=spec, resource_naming=resource_naming, site=site)
    ]


def planned_users(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, site: Site
) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=resource.step_key,
            cluster_url=site.cluster.api_url,
            resource_type=resource.kind,
            name=resource.name,
            uid_step_key=resource.step_key,
        )
        for resources in resources_of_users(resource_naming=resource_naming, spec=spec, keys=site.keys)
        for resource in resources.in_creation_order
    ]


def planned_permissions(
    *, spec: DatabaseSpec, cluster: ConfiguredCluster, uid_step_key: str | None, crdb_guid: UUID | None
) -> list[PlannedResource]:
    if not spec.users:
        return []
    return [
        PlannedResource(
            step_key=PERMISSIONS_STEP_KEY,
            cluster_url=cluster.api_url,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=spec.database.name,
            uid_step_key=uid_step_key,
            crdb_guid=crdb_guid,
        )
    ]
