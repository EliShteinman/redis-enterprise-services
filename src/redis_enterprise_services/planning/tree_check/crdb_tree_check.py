import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    DatabaseTreeCheck,
    permissions_in,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.tree_check.whole_tree_findings import WholeTreeFindings
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener
from redis_enterprise_services.urls.url_format import comparable_url

logger: logging.Logger = logging.getLogger(name=__name__)

type SiteCluster = tuple[SiteTree, ClusterResources]
type Member = tuple[int, str]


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
        self._ensure(
            findings=TreeFindings(database_name=tree.name, crdb_guid=str(tree.crdb_guid)),
            tree=tree,
            addresses=addresses,
        )

    def ensure_the_whole_tree(
        self, *, tree: CrdbTree, addresses: list[ClusterAddress], kept_user_names: set[str]
    ) -> None:
        self._ensure(
            findings=WholeTreeFindings(
                database_name=tree.name, kept_user_names=kept_user_names, crdb_guid=str(tree.crdb_guid)
            ),
            tree=tree,
            addresses=addresses,
        )

    def _ensure(self, *, findings: TreeFindings, tree: CrdbTree, addresses: list[ClusterAddress]) -> None:
        guid: str = str(tree.crdb_guid)
        sites: list[SiteCluster] = [
            (site, self._clusters.open(address=address))
            for site, address in zip(tree.sites, addresses, strict=True)
        ]
        crdbs: list[Crdb | None] = [self._read(cluster=cluster, guid=guid) for _, cluster in sites]
        crdb_is_gone: bool = all(crdb is None for crdb in crdbs)
        if crdb_is_gone:
            report_gone_crdb(findings=findings, tree=tree, cluster_url=sites[0][1].connection.api_url)
        members: list[Member] = [(site.instance_id, cluster.connection.api_url) for site, cluster in sites]
        for (site, cluster), crdb in zip(sites, crdbs, strict=True):
            self._check_site(
                findings=findings,
                tree=tree,
                site=site,
                cluster=cluster,
                crdb=crdb,
                members=members,
                guid=guid,
                crdb_is_gone=crdb_is_gone,
            )
        findings.raise_if_any()

    def _check_site(
        self,
        *,
        findings: TreeFindings,
        tree: CrdbTree,
        site: SiteTree,
        cluster: ClusterResources,
        crdb: Crdb | None,
        members: list[Member],
        guid: str,
        crdb_is_gone: bool,
    ) -> None:
        cluster_url: str = cluster.connection.api_url
        if crdb is None and not crdb_is_gone:
            findings.members_mismatch(cluster_url=cluster_url, name=None)
        elif crdb is not None:
            check_crdb(
                findings=findings, tree=tree, site=site, cluster_url=cluster_url, crdb=crdb, members=members
            )
        self._database_tree_check.collect(
            findings=findings,
            cluster=cluster,
            tree=site.database_tree(name=tree.name),
            crdb_guid=guid,
            crdb_is_gone=crdb_is_gone,
        )

    def _read(self, *, cluster: ClusterResources, guid: str) -> Crdb | None:
        try:
            return none_if_not_found(
                call=lambda: self._crdbs.on(connection=cluster.connection).read(guid=guid)
            )
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=cluster.connection.api_url)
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


def report_gone_crdb(*, findings: TreeFindings, tree: CrdbTree, cluster_url: str) -> None:
    logger.info(
        msg=f"CRDB {tree.crdb_guid} is gone on every site; only its users, roles and ACLs are checked"
    )
    findings.missing_object(
        cluster_url=cluster_url,
        resource_type=ClusterResourceKind.CRDB,
        uid=None,
        name=tree.name,
        user_name=None,
    )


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
    if stored - expected:
        findings.stored_role_permissions_differ(cluster_url=cluster_url, uid=site.db_uid, name=database_name)
    for user in site.permissions:
        if (user.role_uid, user.acl_uid) not in stored:
            findings.missing_stored_role_permission(
                cluster_url=cluster_url, uid=site.db_uid, name=database_name, user_name=user.user_name
            )
