import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_findings import TreeFindings
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener
from redis_enterprise_services.urls.url_format import comparable_url

logger: logging.Logger = logging.getLogger(name=__name__)

type SiteCluster = tuple[SiteTree, ClusterResources]


class CrdbTreeCheck:
    def __init__(
        self,
        *,
        crdbs: CrdbRepositories,
        database_tree_check: DatabaseTreeCheck,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._crdbs: CrdbRepositories = crdbs
        self._database_tree_check: DatabaseTreeCheck = database_tree_check
        self._clusters: ClusterResourcesOpener = clusters

    def ensure_only_the_tree(self, *, tree: CrdbTree, addresses: list[ClusterAddress]) -> None:
        guid: str = str(tree.crdb_guid)
        sites: list[SiteCluster] = [
            (site, self._clusters.open(address=address))
            for site, address in zip(tree.sites, addresses, strict=True)
        ]
        findings: TreeFindings = TreeFindings(database_name=tree.name, crdb_guid=guid)
        read_by_api_url: dict[str, Crdb | None] = {
            cluster.connection.api_url: self._read(cluster=cluster, guid=guid) for _, cluster in sites
        }
        crdb_is_gone: bool = all(crdb is None for crdb in read_by_api_url.values())
        if crdb_is_gone:
            logger.info(msg=f"CRDB {guid} is gone on every site; only its users, roles and ACLs are checked")
        for site, cluster in sites:
            crdb: Crdb | None = read_by_api_url[cluster.connection.api_url]
            if crdb is None and not crdb_is_gone:
                findings.members_mismatch(cluster_url=cluster.connection.api_url, name=None)
            elif crdb is not None:
                check_crdb(findings=findings, tree=tree, sites=sites, cluster=cluster, crdb=crdb)
            self._database_tree_check.collect(
                findings=findings,
                cluster=cluster,
                tree=site.database_tree(name=tree.name),
                crdb_guid=guid,
                crdb_is_gone=crdb_is_gone,
            )
        findings.raise_if_any()

    def _read(self, *, cluster: ClusterResources, guid: str) -> Crdb | None:
        try:
            return none_if_not_found(
                call=lambda: self._crdbs.on(connection=cluster.connection).read(guid=guid)
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=cluster.connection.api_url)
            raise


def check_crdb(
    *, findings: TreeFindings, tree: CrdbTree, sites: list[SiteCluster], cluster: ClusterResources, crdb: Crdb
) -> None:
    cluster_url: str = cluster.connection.api_url
    if crdb.name != tree.name:
        findings.mismatch(
            cluster_url=cluster_url, resource_type=ClusterResourceKind.CRDB, uid=None, name=crdb.name
        )
    if not same_members(instances=crdb.instances, sites=sites):
        findings.members_mismatch(cluster_url=cluster_url, name=crdb.name)
        return
    site: SiteTree = next(site for site, site_cluster in sites if site_cluster is cluster)
    local: CrdbInstance | None = crdb.instance_on(api_url=cluster_url)
    if local is None or local.db_uid != str(site.db_uid):
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site.db_uid,
            name=None,
        )


def same_members(*, instances: list[CrdbInstance], sites: list[SiteCluster]) -> bool:
    return sorted(
        (instance.id, comparable_url(url=instance.cluster.url)) for instance in instances
    ) == sorted((site.instance_id, comparable_url(url=cluster.connection.api_url)) for site, cluster in sites)
