from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    NoMatchingClusterError,
    ResourceMissingError,
)
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.spec.database_tree import SiteTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import (
    Member,
    check_crdb,
    crdb_if_present,
)
from redis_enterprise_services.planning.tree_check.database_tree_check import (
    CrdbPresence,
    DatabaseTreeCheck,
)
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings
from redis_enterprise_services.urls.url_format import is_same_url


class DetachedSiteCheck:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        crdbs: CrdbRepositoryOpener,
        database_tree_check: DatabaseTreeCheck,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._database_tree_check: DatabaseTreeCheck = database_tree_check

    def ensure_detached(
        self, *, address: ClusterAddress, site: SiteTree, guid: str, database_name: str
    ) -> None:
        crdb: Crdb | None = crdb_if_present(crdbs=self._crdbs, address=address, guid=guid)
        if not crdb:
            raise missing_crdb_error(address=address, guid=guid, database_name=database_name)
        others: list[CrdbInstance] = instances_elsewhere(crdb=crdb, address=address)
        if not others:
            raise only_member_error(address=address, guid=guid, database_name=database_name)
        confirmations: list[bool] = [
            self._confirms_the_removal(other=other, address=address, guid=guid, database_name=database_name)
            for other in others
        ]
        if not any(confirmations):
            raise unconfirmed_removal_error(address=address, guid=guid, database_name=database_name)
        self._ensure_the_site_tree(
            address=address, site=site, crdb=crdb, others=others, database_name=database_name
        )

    def _confirms_the_removal(
        self, *, other: CrdbInstance, address: ClusterAddress, guid: str, database_name: str
    ) -> bool:
        other_address: ClusterAddress = self._address_at(api_url=other.cluster.url)
        crdb: Crdb | None = crdb_if_present(crdbs=self._crdbs, address=other_address, guid=guid)
        if crdb and crdb.instance_on(api_url=address.api_url):
            raise still_a_member_error(
                address=address, other=other_address, guid=guid, database_name=database_name
            )
        return bool(crdb)

    def _ensure_the_site_tree(
        self,
        *,
        address: ClusterAddress,
        site: SiteTree,
        crdb: Crdb,
        others: list[CrdbInstance],
        database_name: str,
    ) -> None:
        members: list[Member] = [
            (site.instance_id, address.api_url),
            *((other.id, other.cluster.url) for other in others),
        ]
        findings: TreeFindings = TreeFindings(database_name=database_name, crdb_guid=crdb.guid)
        check_crdb(
            findings=findings,
            database_name=database_name,
            db_uid=site.db_uid,
            cluster_url=address.api_url,
            crdb=crdb,
            members=members,
            permissions=site.permissions,
        )
        self._database_tree_check.collect(
            findings=findings,
            address=address,
            tree=site.database_tree(name=database_name),
            crdb_presence=CrdbPresence(guid=crdb.guid, is_gone=False),
        )
        findings.raise_if_any()

    def _address_at(self, *, api_url: str) -> ClusterAddress:
        for cluster in self._clusters:
            if is_same_url(url=cluster.api_url, other_url=api_url):
                return address_of(cluster=cluster)
        raise NoMatchingClusterError(
            message=f"{api_url} is a member of the CRDB and is not configured, so it cannot be asked "
            "whether the site was removed"
        )


def instances_elsewhere(*, crdb: Crdb, address: ClusterAddress) -> list[CrdbInstance]:
    return [
        instance
        for instance in crdb.instances
        if not is_same_url(url=instance.cluster.url, other_url=address.api_url)
    ]


def crdb_resource(*, address: ClusterAddress, guid: str, database_name: str) -> ErrorResource:
    return ErrorResource(
        cluster_url=address.api_url,
        resource_type=ClusterResourceKind.CRDB,
        uid=None,
        name=database_name,
        crdb_guid=guid,
    )


def missing_crdb_error(*, address: ClusterAddress, guid: str, database_name: str) -> ResourceMissingError:
    return ResourceMissingError(
        message=f"the CRDB {database_name} is not on {address.api_url}, so there is nothing to purge",
        resources=[crdb_resource(address=address, guid=guid, database_name=database_name)],
    )


def only_member_error(*, address: ClusterAddress, guid: str, database_name: str) -> CrdbMembersMismatchError:
    return CrdbMembersMismatchError(
        message=f"{address.api_url} is the only member of the CRDB {database_name}: it was not removed "
        "from it, and a purge would delete the CRDB",
        resources=[crdb_resource(address=address, guid=guid, database_name=database_name)],
    )


def unconfirmed_removal_error(
    *, address: ClusterAddress, guid: str, database_name: str
) -> CrdbMembersMismatchError:
    return CrdbMembersMismatchError(
        message=f"no other member still has the CRDB {database_name}, so nothing confirms that "
        f"{address.api_url} was removed from it, and it may hold the last copy of the data",
        resources=[crdb_resource(address=address, guid=guid, database_name=database_name)],
    )


def still_a_member_error(
    *, address: ClusterAddress, other: ClusterAddress, guid: str, database_name: str
) -> CrdbMembersMismatchError:
    return CrdbMembersMismatchError(
        message=f"{address.api_url} is still a member of the CRDB {database_name} on {other.api_url}, so it "
        "is not purged",
        resources=[crdb_resource(address=other, guid=guid, database_name=database_name)],
    )
