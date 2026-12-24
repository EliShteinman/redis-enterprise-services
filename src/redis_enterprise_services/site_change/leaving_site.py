from redis_enterprise_services.commands.read_results import SitePasswords, active_active_read_result
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.placement import (
    cluster_named,
    distinct_clusters_named,
    index_of_site,
)
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemoval
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.saga.contract.saga_record import SagaRecord


def prepared_site_removal(
    *, configured: list[ConfiguredCluster], tree: CrdbTree, leaving_fqdn: str
) -> SiteRemoval:
    clusters: list[ConfiguredCluster] = distinct_clusters_named(
        clusters=configured, fqdns=[site.cluster for site in tree.sites]
    )
    leaving: ConfiguredCluster = cluster_named(clusters=configured, fqdn=leaving_fqdn)
    leaving_index: int = index_of_site(clusters=clusters, cluster=leaving)
    if clusters == [leaving]:
        raise only_site_error(leaving=leaving, database_name=tree.name)
    return SiteRemoval(sites=Sites.of_crdb(clusters=clusters), tree=tree, leaving_index=leaving_index)


def remaining_sites_result(*, removal: SiteRemoval, record: SagaRecord) -> ActiveActiveDatabaseResult:
    return active_active_read_result(
        guid=removal.tree.crdb_guid,
        sites=[SitePasswords(site=site) for site in removal.remaining_sites],
        record=record,
    )


def only_site_error(*, leaving: ConfiguredCluster, database_name: str) -> InvalidRequestValueError:
    return InvalidRequestValueError(
        message=f"{leaving.fqdn} is the only site of {database_name}, and removing it would delete the CRDB"
    )
