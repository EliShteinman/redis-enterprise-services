from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    CrdbPresence,
    DatabaseTreeCheck,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.urls.url_format import comparable_url

type Member = tuple[int, str]
type AddressedSite = tuple[SiteTree, ClusterAddress]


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
        self._ensure_on(
            tree=tree, addresses=addresses, checked=addressed_sites(tree=tree, addresses=addresses)
        )

    def ensure_the_tree_except_on(
        self, *, unread_index: int, tree: CrdbTree, addresses: list[ClusterAddress]
    ) -> None:
        sites: list[AddressedSite] = addressed_sites(tree=tree, addresses=addresses)
        self._ensure_on(
            tree=tree, addresses=addresses, checked=sites[:unread_index] + sites[unread_index + 1 :]
        )

    def _ensure_on(
        self, *, tree: CrdbTree, addresses: list[ClusterAddress], checked: list[AddressedSite]
    ) -> None:
        guid: str = str(tree.crdb_guid)
        members: list[Member] = members_of(sites=tree.sites, addresses=addresses)
        crdbs: list[Crdb | None] = [
            crdb_if_present(crdbs=self._crdbs, address=address, guid=guid) for _, address in checked
        ]
        crdb_presence: CrdbPresence = CrdbPresence(guid=guid, is_gone=not any(crdbs))
        findings: TreeFindings = TreeFindings(database_name=tree.name, crdb_guid=guid)
        if crdb_presence.is_gone:
            findings.missing(
                cluster_url=checked[0][1].api_url,
                resource_type=ClusterResourceKind.CRDB,
                uid=None,
                name=tree.name,
            )
        for (site, address), crdb in zip(checked, crdbs, strict=True):
            self._check_site(
                findings=findings,
                database_name=tree.name,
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
        database_name: str,
        site: SiteTree,
        address: ClusterAddress,
        crdb: Crdb | None,
        members: list[Member],
        crdb_presence: CrdbPresence,
    ) -> None:
        cluster_url: str = address.api_url
        if crdb:
            check_crdb(
                findings=findings,
                database_name=database_name,
                db_uid=site.db_uid,
                cluster_url=cluster_url,
                crdb=crdb,
                members=members,
                permissions=site.permissions,
            )
        elif not crdb_presence.is_gone:
            findings.members_mismatch(cluster_url=cluster_url, name=None)
        self._database_tree_check.collect(
            findings=findings,
            address=address,
            tree=site.database_tree(name=database_name),
            crdb_presence=crdb_presence,
        )


def crdb_if_present(*, crdbs: CrdbRepositoryOpener, address: ClusterAddress, guid: str) -> Crdb | None:
    try:
        return none_if_not_found(call=lambda: crdbs.open(address=address).read(guid=guid))
    except RedisEnterpriseServicesError as error:
        add_cluster_url_unless_known(error=error, cluster_url=address.api_url)
        raise


def check_crdb(
    *,
    findings: TreeFindings,
    database_name: str,
    db_uid: int,
    cluster_url: str,
    crdb: Crdb,
    members: list[Member],
    permissions: list[UserTree],
) -> None:
    if crdb.name != database_name:
        findings.mismatch(
            cluster_url=cluster_url, resource_type=ClusterResourceKind.CRDB, uid=None, name=crdb.name
        )
    if not same_members(instances=crdb.instances, members=members):
        findings.members_mismatch(cluster_url=cluster_url, name=crdb.name)
        return
    local: CrdbInstance | None = crdb.instance_on(api_url=cluster_url)
    if not local or local.db_uid != str(db_uid):
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=db_uid,
            name=None,
        )
        return
    check_stored_role_permissions(
        findings=findings,
        database_name=database_name,
        db_uid=db_uid,
        cluster_url=cluster_url,
        local=local,
        permissions=permissions,
    )


def addressed_sites(*, tree: CrdbTree, addresses: list[ClusterAddress]) -> list[AddressedSite]:
    return list(zip(tree.sites, addresses, strict=True))


def members_of(*, sites: list[SiteTree], addresses: list[ClusterAddress]) -> list[Member]:
    return [(site.instance_id, address.api_url) for site, address in zip(sites, addresses, strict=True)]


def same_members(*, instances: list[CrdbInstance], members: list[Member]) -> bool:
    return sorted(
        (instance.id, comparable_url(url=instance.cluster.url)) for instance in instances
    ) == sorted((instance_id, comparable_url(url=api_url)) for instance_id, api_url in members)


def check_stored_role_permissions(
    *,
    findings: TreeFindings,
    database_name: str,
    db_uid: int,
    cluster_url: str,
    local: CrdbInstance,
    permissions: list[UserTree],
) -> None:
    stored: set[tuple[int, int]] = {
        (permission.role_uid, permission.redis_acl_uid)
        for permission in local.db_config.roles_permissions or []
    }
    expected: set[tuple[int, int]] = {(user.role_uid, user.acl_uid) for user in permissions}
    if stored != expected:
        findings.mismatch(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=db_uid,
            name=database_name,
        )
