from operator import is_none, is_not_none

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    ForeignResourcesError,
    LocalDatabaseMissingError,
    ResourceMismatchError,
    ResourceMissingError,
)


class TreeFindings:
    def __init__(self, *, database_name: str, crdb_guid: str | None = None) -> None:
        self._database_name: str = database_name
        self._crdb_guid: str | None = crdb_guid
        self._missing: list[ErrorResource] = []
        self._mismatched: list[ErrorResource] = []
        self._members_mismatched: list[ErrorResource] = []
        self._local_databases_missing: list[ErrorResource] = []
        self._foreign: list[ErrorResource] = []

    def missing(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int | None, name: str
    ) -> None:
        add_once(
            found=self._missing,
            resource=self._resource(cluster_url=cluster_url, resource_type=resource_type, uid=uid, name=name),
        )

    def mismatch(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int | None, name: str | None
    ) -> None:
        add_once(
            found=self._mismatched,
            resource=self._resource(cluster_url=cluster_url, resource_type=resource_type, uid=uid, name=name),
        )

    def members_mismatch(self, *, cluster_url: str, name: str | None) -> None:
        add_once(
            found=self._members_mismatched,
            resource=self._resource(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.CRDB, uid=None, name=name
            ),
        )

    def local_database_missing(self, *, cluster_url: str, uid: int, name: str) -> None:
        add_once(
            found=self._local_databases_missing,
            resource=self._resource(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.DATABASE, uid=uid, name=name
            ),
        )

    def foreign(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int, name: str | None = None
    ) -> None:
        add_once(
            found=self._foreign,
            resource=self._resource(cluster_url=cluster_url, resource_type=resource_type, uid=uid, name=name),
        )

    def raise_if_any(self) -> None:
        self._raise_if_missing()
        self._raise_if_mismatched()
        self._raise_if_members_mismatched()
        self._raise_if_local_databases_are_missing()
        self._raise_if_foreign()

    def _raise_if_missing(self) -> None:
        if self._missing:
            raise ResourceMissingError(
                message=f"{len(self._missing)} objects of database {self._database_name} that the request "
                "names are not on the cluster",
                resources=self._missing,
            )

    def _raise_if_mismatched(self) -> None:
        if self._mismatched:
            raise ResourceMismatchError(
                message=f"{len(self._mismatched)} objects of database {self._database_name} hold another "
                "name or kind than the request says",
                resources=self._mismatched,
            )

    def _raise_if_members_mismatched(self) -> None:
        if self._members_mismatched:
            raise CrdbMembersMismatchError(
                message=f"the CRDB {self._database_name} has other members than the request on "
                f"{len(self._members_mismatched)} clusters",
                resources=self._members_mismatched,
            )

    def _raise_if_local_databases_are_missing(self) -> None:
        if self._local_databases_missing:
            raise LocalDatabaseMissingError(
                message=f"the CRDB {self._database_name} lost its local database on "
                f"{len(self._local_databases_missing)} clusters; its delete would hang, so it is not sent",
                resources=self._local_databases_missing,
            )

    def _raise_if_foreign(self) -> None:
        if self._foreign:
            raise ForeignResourcesError(
                message=f"{len(self._foreign)} objects that are not in the request are attached to database "
                f"{self._database_name}",
                resources=self._foreign,
            )

    def _resource(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int | None, name: str | None
    ) -> ErrorResource:
        return ErrorResource(
            cluster_url=cluster_url,
            resource_type=resource_type,
            uid=uid,
            name=name,
            crdb_guid=self._crdb_guid if resource_type is ClusterResourceKind.CRDB else None,
        )


def add_once(*, found: list[ErrorResource], resource: ErrorResource) -> None:
    same: ErrorResource | None = next(
        (item for item in found if is_same_object(first=item, second=resource)), None
    )
    if not same:
        found.append(resource)
    elif is_none(same.name) and is_not_none(resource.name):
        found[found.index(same)] = resource


def is_same_object(*, first: ErrorResource, second: ErrorResource) -> bool:
    return (first.cluster_url, first.resource_type, first.uid) == (
        second.cluster_url,
        second.resource_type,
        second.uid,
    )
