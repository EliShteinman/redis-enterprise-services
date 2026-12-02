import logging
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.planned import UserResourceNaming, planned_resources_by_step_key
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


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
        resource_kinds: dict[ClusterResourceKind, ResourceKind[Any]],
        cluster_resources: ClusterResourcesOpener,
    ) -> None:
        self._resource_kinds: dict[ClusterResourceKind, ResourceKind[Any]] = resource_kinds
        self._cluster_resources: ClusterResourcesOpener = cluster_resources

    def ensure_free(self, *, clusters: list[ConfiguredCluster], requested_names: list[RequestedName]) -> None:
        taken: list[TakenName] = self.find_taken_names(clusters=clusters, requested_names=requested_names)
        if taken:
            message: str = "; ".join(taken_name.describe() for taken_name in taken)
            logger.warning(msg=message)
            raise NameTakenError(message=message)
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
            for name in sorted(names & self._existing_names(resources=resources, kind=kind))
        ]

    def _existing_names(self, *, resources: ClusterResources, kind: ClusterResourceKind) -> set[str]:
        return {found.name for found in resources.of_kind(kind=self._resource_kinds[kind]).list_objects()}


def requested_names(*, spec: DatabaseSpec, resource_naming: UserResourceNaming) -> list[RequestedName]:
    return [
        RequestedName(kind=planned.resource_type, name=planned.name)
        for planned in planned_resources_by_step_key(spec=spec, resource_naming=resource_naming).values()
        if planned.resource_type is not ClusterResourceKind.PERMISSIONS
    ]
