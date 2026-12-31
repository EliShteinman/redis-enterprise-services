from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.tree_check.crdb_checks import (
    CheckedSite,
    Member,
    check_crdb,
    checked_sites,
    members_of,
)
from redis_enterprise_services.planning.tree_check.database_checks import CrdbPresence
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings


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
        self._ensure_on(tree=tree, addresses=addresses, checked=checked_sites(tree=tree, addresses=addresses))

    def ensure_the_tree_except_on(
        self, *, unread_index: int, tree: CrdbTree, addresses: list[ClusterAddress]
    ) -> None:
        sites: list[CheckedSite] = checked_sites(tree=tree, addresses=addresses)
        self._ensure_on(
            tree=tree, addresses=addresses, checked=sites[:unread_index] + sites[unread_index + 1 :]
        )

    def _ensure_on(
        self, *, tree: CrdbTree, addresses: list[ClusterAddress], checked: list[CheckedSite]
    ) -> None:
        guid: str = str(tree.crdb_guid)
        members: list[Member] = members_of(sites=tree.sites, addresses=addresses)
        crdbs: list[Crdb | None] = [self._read(address=site.address, guid=guid) for site in checked]
        crdb_presence: CrdbPresence = CrdbPresence(guid=guid, is_gone=not any(crdbs))
        findings: TreeFindings = TreeFindings(database_name=tree.name, crdb_guid=guid)
        if crdb_presence.is_gone:
            findings.missing(
                cluster_url=checked[0].cluster_url,
                resource_type=ClusterResourceKind.CRDB,
                uid=None,
                name=tree.name,
            )
        self._check_sites(
            findings=findings, checked=checked, crdbs=crdbs, members=members, crdb_presence=crdb_presence
        )
        findings.raise_if_any()

    def _check_sites(
        self,
        *,
        findings: TreeFindings,
        checked: list[CheckedSite],
        crdbs: list[Crdb | None],
        members: list[Member],
        crdb_presence: CrdbPresence,
    ) -> None:
        for site, crdb in zip(checked, crdbs, strict=True):
            if not crdb and not crdb_presence.is_gone:
                findings.members_mismatch(cluster_url=site.cluster_url, name=None)
            self.check_site(
                findings=findings, site=site, crdb=crdb, members=members, crdb_presence=crdb_presence
            )

    def check_site(
        self,
        *,
        findings: TreeFindings,
        site: CheckedSite,
        crdb: Crdb | None,
        members: list[Member],
        crdb_presence: CrdbPresence,
    ) -> None:
        if crdb:
            check_crdb(findings=findings, site=site, crdb=crdb, members=members)
        self._database_tree_check.collect(
            findings=findings, address=site.address, tree=site.tree, crdb_presence=crdb_presence
        )

    def _read(self, *, address: ClusterAddress, guid: str) -> Crdb | None:
        try:
            return none_if_not_found(call=lambda: self._crdbs.open(address=address).read(guid=guid))
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=address.api_url)
            raise
