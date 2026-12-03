import logging

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import (
    CrdbMembersMismatchError,
    ForeignResourcesError,
    LocalDatabaseMissingError,
    ResourceMismatchError,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class TreeFindings:
    def __init__(self, *, database_name: str, crdb_guid: str | None = None) -> None:
        self._database_name: str = database_name
        self._crdb_guid: str | None = crdb_guid
        self._mismatched: list[ErrorResource] = []
        self._members_mismatched: list[ErrorResource] = []
        self._local_databases_missing: list[ErrorResource] = []
        self._foreign: list[ErrorResource] = []

    def mismatch(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int | None, name: str | None
    ) -> None:
        add_once(
            found=self._mismatched,
            resource=ErrorResource(
                cluster_url=cluster_url,
                resource_type=resource_type,
                uid=uid,
                name=name,
                crdb_guid=self._crdb_guid if resource_type is ClusterResourceKind.CRDB else None,
            ),
        )

    def members_mismatch(self, *, cluster_url: str, name: str | None) -> None:
        add_once(
            found=self._members_mismatched,
            resource=ErrorResource(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.CRDB,
                name=name,
                crdb_guid=self._crdb_guid,
            ),
        )

    def local_database_missing(self, *, cluster_url: str, uid: int, name: str) -> None:
        add_once(
            found=self._local_databases_missing,
            resource=ErrorResource(
                cluster_url=cluster_url, resource_type=ClusterResourceKind.DATABASE, uid=uid, name=name
            ),
        )

    def foreign(
        self, *, cluster_url: str, resource_type: ClusterResourceKind, uid: int, name: str | None = None
    ) -> None:
        add_once(
            found=self._foreign,
            resource=ErrorResource(cluster_url=cluster_url, resource_type=resource_type, uid=uid, name=name),
        )

    def missing_object(
        self,
        *,
        cluster_url: str,
        resource_type: ClusterResourceKind,
        uid: int | None,
        name: str,
        user_name: str | None,
    ) -> None:
        logger.info(msg=f"{resource_type} {name} (uid {uid}) on {cluster_url} is already gone")

    def missing_role_permission(self, *, cluster_url: str, uid: int, name: str, user_name: str) -> None:
        logger.info(msg=f"database {name} (uid {uid}) on {cluster_url} no longer links user {user_name}")

    def stored_role_permissions_differ(self, *, cluster_url: str, uid: int, name: str) -> None:
        logger.info(msg=f"the CRDB stores other pairs for database {name} (uid {uid}) on {cluster_url}")

    def missing_stored_role_permission(
        self, *, cluster_url: str, uid: int, name: str, user_name: str
    ) -> None:
        logger.info(
            msg=f"the CRDB no longer stores the pair of user {user_name} for database {name} (uid {uid}) "
            f"on {cluster_url}"
        )

    def role_left_by_its_deleted_database(self, *, cluster_url: str, uid: int, name: str) -> None:
        logger.info(msg=f"role {name} (uid {uid}) on {cluster_url} was left by its deleted database")

    def raise_if_any(self) -> None:
        if self._mismatched:
            raise ResourceMismatchError(
                message=f"{len(self._mismatched)} objects of database {self._database_name} hold another "
                "name or kind than the request says",
                resources=self._mismatched,
            )
        if self._members_mismatched:
            raise CrdbMembersMismatchError(
                message=f"the CRDB {self._database_name} has other members than the request on "
                f"{len(self._members_mismatched)} clusters",
                resources=self._members_mismatched,
            )
        if self._local_databases_missing:
            raise LocalDatabaseMissingError(
                message=f"the CRDB {self._database_name} lost its local database on "
                f"{len(self._local_databases_missing)} clusters; its delete would hang, so it is not sent",
                resources=self._local_databases_missing,
            )
        if self._foreign:
            raise ForeignResourcesError(
                message=f"{len(self._foreign)} objects that are not in the request are attached to database "
                f"{self._database_name}",
                resources=self._foreign,
            )


def add_once(*, found: list[ErrorResource], resource: ErrorResource) -> None:
    for index, item in enumerate(found):
        if (item.cluster_url, item.resource_type, item.uid) == (
            resource.cluster_url,
            resource.resource_type,
            resource.uid,
        ):
            if item.name is None and resource.name is not None:
                found[index] = resource
            return
    found.append(resource)
