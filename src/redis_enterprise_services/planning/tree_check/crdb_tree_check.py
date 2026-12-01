import logging

from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.rejection_kind import none_if_not_found
from redis_enterprise_services.crdbs.models import Crdb, CrdbInstance
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    DatabaseTreeCheck,
    expected_permissions,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.planning.tree_check.whole_tree_findings import WholeTreeFindings
from redis_enterprise_services.urls.url_format import comparable_url

logger: logging.Logger = logging.getLogger(name=__name__)

type SiteTarget = tuple[SiteTree, ClusterTarget]


class CrdbTreeCheck:
    def __init__(
        self,
        *,
        crdbs: RestCrdbRepository,
        database_tree_check: DatabaseTreeCheck,
    ) -> None:
        self._crdbs: RestCrdbRepository = crdbs
        self._database_tree_check: DatabaseTreeCheck = database_tree_check

    def ensure_only_the_tree(self, *, tree: CrdbTree, targets: list[ClusterTarget]) -> None:
        findings: TreeFindings = TreeFindings(database_name=tree.name, crdb_guid=str(tree.crdb_guid))
        self._collect(findings=findings, tree=tree, targets=targets)
        findings.raise_if_any()

    def ensure_the_whole_tree(
        self, *, tree: CrdbTree, targets: list[ClusterTarget], kept_user_names: set[str]
    ) -> None:
        findings: WholeTreeFindings = WholeTreeFindings(
            database_name=tree.name, kept_user_names=kept_user_names, crdb_guid=str(tree.crdb_guid)
        )
        self._collect(findings=findings, tree=tree, targets=targets)
        findings.raise_if_any()

    def _collect(self, *, findings: TreeFindings, tree: CrdbTree, targets: list[ClusterTarget]) -> None:
        guid: str = str(tree.crdb_guid)
        sites: list[SiteTarget] = list(zip(tree.sites, targets, strict=True))
        read_by_api_url: dict[str, Crdb | None] = {
            target.api_url: self._read(target=target, guid=guid) for _, target in sites
        }
        crdb_is_gone: bool = all(crdb is None for crdb in read_by_api_url.values())
        if crdb_is_gone:
            logger.info(msg=f"CRDB {guid} is gone on every site; only its users, roles and ACLs are checked")
            findings.missing_object(
                cluster_url=sites[0][1].api_url,
                resource_type=ResourceType.CRDB,
                uid=None,
                name=tree.name,
                user_name=None,
            )
        for site, target in sites:
            crdb: Crdb | None = read_by_api_url[target.api_url]
            if crdb is None and not crdb_is_gone:
                findings.members_mismatch(cluster_url=target.api_url, name=None)
            elif crdb is not None:
                self._check_crdb(findings=findings, tree=tree, sites=sites, target=target, crdb=crdb)
            self._database_tree_check.collect(
                findings=findings,
                target=target,
                tree=site.database_tree(name=tree.name),
                crdb_guid=guid,
                crdb_is_gone=crdb_is_gone,
            )

    def _read(self, *, target: ClusterTarget, guid: str) -> Crdb | None:
        try:
            return none_if_not_found(call=lambda: self._crdbs.read(target=target, guid=guid))
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=target.api_url)
            raise

    def _check_crdb(
        self,
        *,
        findings: TreeFindings,
        tree: CrdbTree,
        sites: list[SiteTarget],
        target: ClusterTarget,
        crdb: Crdb,
    ) -> None:
        if crdb.name != tree.name:
            findings.mismatch(
                cluster_url=target.api_url, resource_type=ResourceType.CRDB, uid=None, name=crdb.name
            )
        if not same_members(instances=crdb.instances, sites=sites):
            findings.members_mismatch(cluster_url=target.api_url, name=crdb.name)
            return
        site: SiteTree = next(site for site, site_target in sites if site_target is target)
        local: CrdbInstance | None = crdb.instance_on(api_url=target.api_url)
        if local is None or local.db_uid != str(site.db_uid):
            findings.mismatch(
                cluster_url=target.api_url,
                resource_type=ResourceType.DATABASE,
                uid=site.db_uid,
                name=None,
            )
            return
        stored: set[tuple[int, int]] = {
            (pair.role_uid, pair.redis_acl_uid)
            for pair in self._database_tree_check.permissions_in(
                fields=local.db_config, subject=f"CRDB {crdb.guid} instance {local.id}"
            )
        }
        if stored - expected_permissions(tree=site.database_tree(name=tree.name)):
            findings.stored_pairs_differ(cluster_url=target.api_url, uid=site.db_uid, name=tree.name)
        for user in site.permissions:
            if (user.role_uid, user.acl_uid) not in stored:
                findings.missing_stored_pair(
                    cluster_url=target.api_url, uid=site.db_uid, name=tree.name, user_name=user.user_name
                )


def same_members(*, instances: list[CrdbInstance], sites: list[SiteTarget]) -> bool:
    return sorted(
        (instance.id, comparable_url(url=instance.cluster.url)) for instance in instances
    ) == sorted((site.instance_id, comparable_url(url=target.api_url)) for site, target in sites)
