import logging
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError, with_cluster_url
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import UserResourceNaming, user_resources
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class ListNames(Protocol):
    def __call__(self, *, resources: ClusterResources) -> set[str]: ...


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
        cluster_resources: ClusterResourcesOpener,
    ) -> None:
        self._list_names_by_kind: dict[ClusterResourceKind, ListNames] = list_names_by_kind
        self._cluster_resources: ClusterResourcesOpener = cluster_resources

    def ensure_free(self, *, clusters: list[ConfiguredCluster], requested_names: list[RequestedName]) -> None:
        reject_taken_names(taken=self.find_taken_names(clusters=clusters, requested_names=requested_names))
        logger.info(msg=f"{len(requested_names)} names are free on {[cluster.fqdn for cluster in clusters]}")

    def find_taken_names(
        self, *, clusters: list[ConfiguredCluster], requested_names: list[RequestedName]
    ) -> list[TakenName]:
        names_by_kind: dict[ClusterResourceKind, set[str]] = {}
        for requested in requested_names:
            names_by_kind.setdefault(requested.kind, set()).add(requested.name)
        return [
            taken
            for cluster in clusters
            for taken in self._taken_on_cluster(cluster=cluster, names_by_kind=names_by_kind)
        ]

    def _taken_on_cluster(
        self, *, cluster: ConfiguredCluster, names_by_kind: dict[ClusterResourceKind, set[str]]
    ) -> list[TakenName]:
        resources: ClusterResources = self._cluster_resources.open(address=address_of(cluster=cluster))
        return [
            TakenName(kind=kind, name=name, cluster_fqdn=cluster.fqdn)
            for kind, names in names_by_kind.items()
            for name in sorted(self._existing(resources=resources, kind=kind, names=names))
        ]

    def _existing(
        self, *, resources: ClusterResources, kind: ClusterResourceKind, names: set[str]
    ) -> set[str]:
        try:
            return names & self._list_names_by_kind[kind](resources=resources)
        except RedisEnterpriseServicesError as error:
            with_cluster_url(error=error, cluster_url=resources.connection.api_url)
            raise


def reject_taken_names(*, taken: list[TakenName]) -> None:
    if taken:
        message: str = "; ".join(taken_name.describe() for taken_name in taken)
        logger.warning(msg=message)
        raise NameTakenError(message=message)


def requested_names(*, spec: DatabaseSpec, resource_naming: UserResourceNaming) -> list[RequestedName]:
    return [
        RequestedName(kind=ClusterResourceKind.DATABASE, name=spec.database.name),
        *requested_user_names(
            database_name=spec.database.name,
            user_names=[user.name for user in spec.users],
            resource_naming=resource_naming,
        ),
    ]


def requested_user_names(
    *, database_name: str, user_names: list[str], resource_naming: UserResourceNaming
) -> list[RequestedName]:
    return [
        RequestedName(kind=resource.kind, name=resource.name)
        for user_name in user_names
        for resource in user_resources(
            naming=resource_naming, database_name=database_name, user_name=user_name, keys=SINGLE_SITE_KEYS
        ).in_creation_order()
    ]


def name_lister_of(*, kind: ResourceKind[Any]) -> ListNames:
    def list_names(*, resources: ClusterResources) -> set[str]:
        return {found.name for found in resources.of_kind(kind=kind).list_objects()}

    return list_names


def names_of_all(*listers: ListNames) -> ListNames:
    def list_names(*, resources: ClusterResources) -> set[str]:
        return {name for lister in listers for name in lister(resources=resources)}

    return list_names


def crdb_name_lister_of(*, crdbs: CrdbRepositories) -> ListNames:
    def list_names(*, resources: ClusterResources) -> set[str]:
        return crdbs.on(connection=resources.connection).list_crdb_names()

    return list_names


def name_listers_counting_crdb_names(
    *, resource_kinds: dict[ClusterResourceKind, ResourceKind[Any]], crdbs: CrdbRepositories
) -> dict[ClusterResourceKind, ListNames]:
    name_listers: dict[ClusterResourceKind, ListNames] = {
        kind: name_lister_of(kind=resource_kind) for kind, resource_kind in resource_kinds.items()
    }
    name_listers[ClusterResourceKind.DATABASE] = names_of_all(
        name_listers[ClusterResourceKind.DATABASE], crdb_name_lister_of(crdbs=crdbs)
    )
    return name_listers
