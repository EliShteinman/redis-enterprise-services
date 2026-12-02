import logging

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorResource
from redis_enterprise_services.exceptions.planning import ResourceMissingError
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings, add_once

logger: logging.Logger = logging.getLogger(name=__name__)


class WholeTreeFindings(TreeFindings):
    def __init__(
        self, *, database_name: str, kept_user_names: set[str], crdb_guid: str | None = None
    ) -> None:
        super().__init__(database_name=database_name, crdb_guid=crdb_guid)
        self._kept_user_names: set[str] = kept_user_names
        self._missing_objects: list[ErrorResource] = []

    def missing_object(
        self,
        *,
        cluster_url: str,
        resource_type: ClusterResourceKind,
        uid: int | None,
        name: str,
        user_name: str | None,
    ) -> None:
        if self._is_removed(user_name=user_name):
            super().missing_object(
                cluster_url=cluster_url, resource_type=resource_type, uid=uid, name=name, user_name=user_name
            )
            return
        add_once(
            found=self._missing_objects,
            resource=ErrorResource(
                cluster_url=cluster_url,
                resource_type=resource_type,
                uid=uid,
                name=name,
                crdb_guid=self._crdb_guid if resource_type is ClusterResourceKind.CRDB else None,
            ),
        )

    def local_database_missing(self, *, cluster_url: str, uid: int, name: str) -> None:
        self.missing_object(
            cluster_url=cluster_url,
            resource_type=ClusterResourceKind.DATABASE,
            uid=uid,
            name=name,
            user_name=None,
        )

    def stored_role_permissions_differ(self, *, cluster_url: str, uid: int, name: str) -> None:
        self.mismatch(cluster_url=cluster_url, resource_type=ClusterResourceKind.DATABASE, uid=uid, name=name)

    def missing_role_permission(self, *, cluster_url: str, uid: int, name: str, user_name: str) -> None:
        if self._is_removed(user_name=user_name):
            super().missing_role_permission(cluster_url=cluster_url, uid=uid, name=name, user_name=user_name)
            return
        self.mismatch(cluster_url=cluster_url, resource_type=ClusterResourceKind.DATABASE, uid=uid, name=name)

    def missing_stored_role_permission(
        self, *, cluster_url: str, uid: int, name: str, user_name: str
    ) -> None:
        if self._is_removed(user_name=user_name):
            super().missing_stored_role_permission(
                cluster_url=cluster_url, uid=uid, name=name, user_name=user_name
            )
            return
        self.mismatch(cluster_url=cluster_url, resource_type=ClusterResourceKind.DATABASE, uid=uid, name=name)

    def role_left_by_its_deleted_database(self, *, cluster_url: str, uid: int, name: str) -> None:
        self.foreign(cluster_url=cluster_url, resource_type=ClusterResourceKind.ROLE, uid=uid, name=name)

    def raise_if_any(self) -> None:
        if self._missing_objects:
            message: str = (
                f"{len(self._missing_objects)} objects of database {self._database_name} that the request "
                "names are not on the cluster"
            )
            logger.warning(msg=message)
            raise ResourceMissingError(message=message, resources=self._missing_objects)
        super().raise_if_any()

    def _is_removed(self, *, user_name: str | None) -> bool:
        return user_name is not None and user_name not in self._kept_user_names
