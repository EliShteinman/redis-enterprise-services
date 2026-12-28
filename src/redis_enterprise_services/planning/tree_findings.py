from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import (
    ForeignResourcesError,
    ResourceMismatchError,
    ResourceMissingError,
)


class TreeFindings:
    def __init__(self, *, cluster_url: str) -> None:
        self._cluster_url: str = cluster_url
        self._missing: list[ErrorResource] = []
        self._mismatched: list[ErrorResource] = []
        self._foreign: list[ErrorResource] = []

    def missing(self, *, resource_type: ClusterResourceKind, uid: int, name: str) -> None:
        add_once(
            found=self._missing, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def mismatch(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._mismatched, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def foreign(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None = None) -> None:
        add_once(
            found=self._foreign, resource=self._resource(resource_type=resource_type, uid=uid, name=name)
        )

    def raise_if_any(self, *, database_name: str) -> None:
        if self._missing:
            raise ResourceMissingError(
                message=f"{len(self._missing)} objects of database {database_name} that the request names "
                f"are not on {self._cluster_url}",
                resources=self._missing,
            )
        if self._mismatched:
            raise ResourceMismatchError(
                message=f"{len(self._mismatched)} objects of database {database_name} on {self._cluster_url} "
                "hold another name or kind than the request says",
                resources=self._mismatched,
            )
        if self._foreign:
            raise ForeignResourcesError(
                message=f"{len(self._foreign)} objects that are not in the request are attached to database "
                f"{database_name} on {self._cluster_url}",
                resources=self._foreign,
            )

    def _resource(self, *, resource_type: ClusterResourceKind, uid: int, name: str | None) -> ErrorResource:
        return ErrorResource(cluster_url=self._cluster_url, resource_type=resource_type, uid=uid, name=name)


def add_once(*, found: list[ErrorResource], resource: ErrorResource) -> None:
    if all(
        (item.cluster_url, item.resource_type, item.uid)
        != (resource.cluster_url, resource.resource_type, resource.uid)
        for item in found
    ):
        found.append(resource)
