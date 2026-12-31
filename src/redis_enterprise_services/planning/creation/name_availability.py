import logging
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import (
    RedisEnterpriseServicesError,
    add_cluster_url_unless_known,
)
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming, resources_of_named_users
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class ListNames(Protocol):
    def __call__(self, *, address: ClusterAddress) -> set[str]: ...


class RequestedName(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    kind: ClusterResourceKind
    name: str


class TakenName(RequestedName):
    cluster_fqdn: str

    def describe(self) -> str:
        return f"{self.kind} {self.name} exists on {self.cluster_fqdn}"


class NameAvailability:
    def __init__(
        self,
        *,
        list_names_by_kind: dict[ClusterResourceKind, ListNames],
    ) -> None:
        self._list_names_by_kind: dict[ClusterResourceKind, ListNames] = list_names_by_kind

    def ensure_free(self, *, clusters: list[ConfiguredCluster], names: list[RequestedName]) -> None:
        reject_taken_names(taken=self.find_taken_names(clusters=clusters, names=names))
        logger.info(msg=f"{len(names)} names are free on {[cluster.fqdn for cluster in clusters]}")

    def find_taken_names(
        self, *, clusters: list[ConfiguredCluster], names: list[RequestedName]
    ) -> list[TakenName]:
        names_by_kind: dict[ClusterResourceKind, set[str]] = grouped_by_kind(names=names)
        return [
            taken
            for cluster in clusters
            for taken in self._taken_on_cluster(cluster=cluster, names_by_kind=names_by_kind)
        ]

    def _taken_on_cluster(
        self, *, cluster: ConfiguredCluster, names_by_kind: dict[ClusterResourceKind, set[str]]
    ) -> list[TakenName]:
        address: ClusterAddress = address_of(cluster=cluster)
        return [
            TakenName(kind=kind, name=name, cluster_fqdn=cluster.fqdn)
            for kind, names in names_by_kind.items()
            for name in sorted(self._existing(address=address, kind=kind, names=names))
        ]

    def _existing(self, *, address: ClusterAddress, kind: ClusterResourceKind, names: set[str]) -> set[str]:
        try:
            return names & self._list_names_by_kind[kind](address=address)
        except RedisEnterpriseServicesError as error:
            add_cluster_url_unless_known(error=error, cluster_url=address.api_url)
            raise


def reject_taken_names(*, taken: list[TakenName]) -> None:
    if taken:
        message: str = "; ".join(taken_name.describe() for taken_name in taken)
        logger.warning(msg=message)
        raise NameTakenError(message=message)


def grouped_by_kind(*, names: list[RequestedName]) -> dict[ClusterResourceKind, set[str]]:
    names_by_kind: dict[ClusterResourceKind, set[str]] = {}
    for requested in names:
        names_by_kind.setdefault(requested.kind, set()).add(requested.name)
    return names_by_kind


def requested_names(*, spec: DatabaseSpec, resource_naming: UserResourceNaming) -> list[RequestedName]:
    return requested_tree_names(
        database_name=spec.database.name,
        user_names=[user.name for user in spec.users],
        resource_naming=resource_naming,
    )


def requested_tree_names(
    *, database_name: str, user_names: list[str], resource_naming: UserResourceNaming
) -> list[RequestedName]:
    return [
        RequestedName(kind=ClusterResourceKind.DATABASE, name=database_name),
        *requested_user_names(
            database_name=database_name, user_names=user_names, resource_naming=resource_naming
        ),
    ]


def requested_user_names(
    *, database_name: str, user_names: list[str], resource_naming: UserResourceNaming
) -> list[RequestedName]:
    return [
        RequestedName(kind=resource.kind, name=resource.name)
        for resources in resources_of_named_users(
            resource_naming=resource_naming,
            database_name=database_name,
            user_names=user_names,
            keys=SINGLE_SITE_KEYS,
        )
        for resource in resources.in_creation_order
    ]


def name_lister_of(*, repositories: ResourceRepositoryOpener[Any, Any]) -> ListNames:
    def list_names(*, address: ClusterAddress) -> set[str]:
        return {found.name for found in repositories.open(address=address).list_objects()}

    return list_names


def names_of_all(*listers: ListNames) -> ListNames:
    def list_names(*, address: ClusterAddress) -> set[str]:
        return {name for lister in listers for name in lister(address=address)}

    return list_names


def crdb_name_lister_of(*, crdbs: CrdbRepositoryOpener) -> ListNames:
    def list_names(*, address: ClusterAddress) -> set[str]:
        return crdbs.open(address=address).list_crdb_names()

    return list_names


def name_listers_counting_crdb_names(
    *,
    repositories: dict[ClusterResourceKind, ResourceRepositoryOpener[Any, Any]],
    crdbs: CrdbRepositoryOpener,
) -> dict[ClusterResourceKind, ListNames]:
    name_listers: dict[ClusterResourceKind, ListNames] = {
        kind: name_lister_of(repositories=repository_opener)
        for kind, repository_opener in repositories.items()
    }
    name_listers[ClusterResourceKind.DATABASE] = names_of_all(
        name_listers[ClusterResourceKind.DATABASE], crdb_name_lister_of(crdbs=crdbs)
    )
    return name_listers
