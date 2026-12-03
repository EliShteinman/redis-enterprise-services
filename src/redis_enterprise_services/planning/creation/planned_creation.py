from uuid import UUID

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY, DATABASE_STEP_KEY, PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned import UserResourceNaming, user_resources
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS, SiteKeys, Sites
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec


def planned_single_site_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, cluster: ConfiguredCluster
) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=DATABASE_STEP_KEY,
            cluster_url=cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=spec.database.name,
            uid_step_key=DATABASE_STEP_KEY,
        ),
        *planned_users(spec=spec, resource_naming=resource_naming, cluster=cluster, keys=SINGLE_SITE_KEYS),
        *planned_permissions(spec=spec, cluster=cluster, uid_step_key=DATABASE_STEP_KEY, crdb_guid=None),
    ]


def planned_active_active_creation(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, sites: Sites, crdb_guid: UUID | None
) -> list[PlannedResource]:
    coordinator: ConfiguredCluster = sites.coordinator.cluster
    return [
        PlannedResource(
            step_key=CRDB_STEP_KEY,
            cluster_url=coordinator.api_url,
            resource_type=ClusterResourceKind.CRDB,
            name=spec.database.name,
            uid_step_key=CRDB_STEP_KEY,
            crdb_guid=crdb_guid,
        ),
        *(
            planned
            for site in sites.members
            for planned in planned_users(
                spec=spec, resource_naming=resource_naming, cluster=site.cluster, keys=site.keys
            )
        ),
        *planned_permissions(spec=spec, cluster=coordinator, uid_step_key=CRDB_STEP_KEY, crdb_guid=crdb_guid),
    ]


def planned_users(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming, cluster: ConfiguredCluster, keys: SiteKeys
) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=resource.step_key,
            cluster_url=cluster.api_url,
            resource_type=resource.kind,
            name=resource.name,
            uid_step_key=resource.step_key,
        )
        for user in spec.users
        for resource in user_resources(
            naming=resource_naming, database_name=spec.database.name, user_name=user.name, keys=keys
        ).in_creation_order()
    ]


def planned_permissions(
    *, spec: DatabaseSpec, cluster: ConfiguredCluster, uid_step_key: str, crdb_guid: UUID | None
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
