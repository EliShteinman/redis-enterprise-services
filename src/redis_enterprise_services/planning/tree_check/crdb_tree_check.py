from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, DatabaseTree, SiteTree
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    CrdbPresence,
    DatabaseTreeCheck,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.urls.url_format import comparable_url

type Member = tuple[int, str]


class CheckedSite(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    database_name: str
    address: ClusterAddress
    site: SiteTree

    @property
    def cluster_url(self) -> str:
        return self.address.api_url

    @property
    def tree(self) -> DatabaseTree:
        return self.site.database_tree(name=self.database_name)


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
        crdbs: list[Crdb | None] = [
            crdb_if_present(crdbs=self._crdbs, address=site.address, guid=guid) for site in checked
        ]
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


def crdb_if_present(*, crdbs: CrdbRepositoryOpener, address: ClusterAddress, guid: str) -> Crdb | None:
    try:
        return none_if_not_found(call=lambda: crdbs.open(address=address).read(guid=guid))
    except RedisEnterpriseServicesError as error:
        add_cluster_url_unless_known(error=error, cluster_url=address.api_url)
        raise


def check_crdb(*, findings: TreeFindings, site: CheckedSite, crdb: Crdb, members: list[Member]) -> None:
    if crdb.name != site.database_name:
        findings.mismatch(
            cluster_url=site.cluster_url, resource_type=ClusterResourceKind.CRDB, uid=None, name=crdb.name
        )
    if not same_members(instances=crdb.instances, members=members):
        findings.members_mismatch(cluster_url=site.cluster_url, name=crdb.name)
        return
    check_local_instance(findings=findings, site=site, local=crdb.instance_on(api_url=site.cluster_url))


def check_local_instance(*, findings: TreeFindings, site: CheckedSite, local: CrdbInstance | None) -> None:
    if not local or local.db_uid != str(site.site.db_uid):
        findings.mismatch(
            cluster_url=site.cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site.site.db_uid,
            name=None,
        )
        return
    check_stored_role_permissions(findings=findings, site=site, local=local)


def checked_sites(*, tree: CrdbTree, addresses: list[ClusterAddress]) -> list[CheckedSite]:
    return [
        CheckedSite(database_name=tree.name, address=address, site=site)
        for site, address in zip(tree.sites, addresses, strict=True)
    ]


def members_of(*, sites: list[SiteTree], addresses: list[ClusterAddress]) -> list[Member]:
    return [(site.instance_id, address.api_url) for site, address in zip(sites, addresses, strict=True)]


def same_members(*, instances: list[CrdbInstance], members: list[Member]) -> bool:
    return sorted(
        (instance.id, comparable_url(url=instance.cluster.url)) for instance in instances
    ) == sorted((instance_id, comparable_url(url=api_url)) for instance_id, api_url in members)


def check_stored_role_permissions(*, findings: TreeFindings, site: CheckedSite, local: CrdbInstance) -> None:
    stored: set[tuple[int, int]] = {
        (permission.role_uid, permission.redis_acl_uid)
        for permission in local.db_config.roles_permissions or []
    }
    expected: set[tuple[int, int]] = {(user.role_uid, user.acl_uid) for user in site.site.permissions}
    if stored != expected:
        findings.mismatch(
            cluster_url=site.cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=site.site.db_uid,
            name=site.database_name,
        )
