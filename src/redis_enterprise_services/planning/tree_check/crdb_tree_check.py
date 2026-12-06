from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    CrdbPresence,
    DatabaseTreeCheck,
    permissions_in,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.urls.url_format import comparable_url

type SiteCluster = tuple[SiteTree, ClusterAddress]
type Member = tuple[int, str]


class CrdbTreeCheck:
    def __init__(
        self,
        *,
        crdbs: CrdbRepositoryOpener,
        database_tree_check: DatabaseTreeCheck,
    ) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._database_tree_check: DatabaseTreeCheck = database_tree_check

    def ensure_exactly_the_tree(self, *, tree: CrdbTree, addresses: list[ClusterAddress]) -> None:
        guid: str = str(tree.crdb_guid)
        sites: list[SiteCluster] = list(zip(tree.sites, addresses, strict=True))
        crdbs: list[Crdb | None] = [self._read(address=address, guid=guid) for _, address in sites]
        crdb_is_gone: bool = all(crdb is None for crdb in crdbs)
        findings: TreeFindings = TreeFindings(database_name=tree.name, crdb_guid=guid)
        if crdb_is_gone:
            findings.missing(
                cluster_url=sites[0][1].api_url,
                resource_type=ClusterResourceKind.CRDB,
                uid=None,
                name=tree.name,
            )
        crdb_presence: CrdbPresence = CrdbPresence(guid=guid, is_gone=crdb_is_gone)
        members: list[Member] = [(site.instance_id, address.api_url) for site, address in sites]
        for (site, address), crdb in zip(sites, crdbs, strict=True):
            self._check_site(
                findings=findings,
                tree=tree,
                site=site,
                address=address,
                crdb=crdb,
                members=members,
                crdb_presence=crdb_presence,
            )
        findings.raise_if_any()

    def _check_site(
        self,
        *,
        findings: TreeFindings,
        tree: CrdbTree,
        site: SiteTree,
        address: ClusterAddress,
        crdb: Crdb | None,
        members: list[Member],
        crdb_presence: CrdbPresence,
    ) -> None:
        cluster_url: str = address.api_url
        if crdb is None and not crdb_presence.is_gone:
            findings.members_mismatch(cluster_url=cluster_url, name=None)
        elif crdb is not None:
            check_crdb(
                findings=findings, tree=tree, site=site, cluster_url=cluster_url, crdb=crdb, members=members
            )
        self._database_tree_check.collect(
            findings=findings,
            address=address,
            tree=site.database_tree(name=tree.name),
            crdb_presence=crdb_presence,
        )

    def _read(self, *, address: ClusterAddress, guid: str) -> Crdb | None:
        try:
            return none_if_not_found(call=lambda: self._crdbs.open(address=address).read(guid=guid))
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=address.api_url)
            raise


def check_crdb(
    *,
    findings: TreeFindings,
    tree: CrdbTree,
    site: SiteTree,
    cluster_url: str,
    crdb: Crdb,
    members: list[Member],
) -> None:
    if crdb.name != tree.name:
        findings.mismatch(
            cluster_url=cluster_url, resource_type=ClusterResourceKind.CRDB, uid=None, name=crdb.name
        )
    if not same_members(instances=crdb.instances, members=members):
        findings.members_mismatch(cluster_url=cluster_url, name=crdb.name)
        return
    local: CrdbInstance | None = crdb.instance_on(api_url=cluster_url)
    if local is None or local.db_uid != str(site.db_uid):
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site.db_uid,
            name=None,
        )
        return
    check_stored_role_permissions(
        findings=findings,
        database_name=tree.name,
        site=site,
        cluster_url=cluster_url,
        guid=crdb.guid,
        local=local,
    )


def same_members(*, instances: list[CrdbInstance], members: list[Member]) -> bool:
    return sorted(
        (instance.id, comparable_url(url=instance.cluster.url)) for instance in instances
    ) == sorted((instance_id, comparable_url(url=api_url)) for instance_id, api_url in members)


def check_stored_role_permissions(
    *,
    findings: TreeFindings,
    database_name: str,
    site: SiteTree,
    cluster_url: str,
    guid: str,
    local: CrdbInstance,
) -> None:
    stored: set[tuple[int, int]] = {
        (permission.role_uid, permission.redis_acl_uid)
        for permission in permissions_in(fields=local.db_config, subject=f"CRDB {guid} instance {local.id}")
    }
    expected: set[tuple[int, int]] = {(user.role_uid, user.acl_uid) for user in site.permissions}
    if stored != expected:
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site.db_uid,
            name=database_name,
        )
