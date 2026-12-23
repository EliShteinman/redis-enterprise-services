from typing import Any

from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.stored_objects import (
    StoredAcl,
    StoredDatabase,
    StoredRole,
    StoredUser,
)
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener


class ResourceRepositoryOpeners:
    def __init__(self, *, connections: ClusterConnections, kinds: ResourceKinds) -> None:
        self.database: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase] = ResourceRepositoryOpener(
            connections=connections, kind=kinds.database
        )
        self.acl: ResourceRepositoryOpener[NewAcl, StoredAcl] = ResourceRepositoryOpener(
            connections=connections, kind=kinds.acl
        )
        self.role: ResourceRepositoryOpener[NewRole, StoredRole] = ResourceRepositoryOpener(
            connections=connections, kind=kinds.role
        )
        self.user: ResourceRepositoryOpener[NewUser, StoredUser] = ResourceRepositoryOpener(
            connections=connections, kind=kinds.user
        )

    @property
    def by_cluster_resource_kind(self) -> dict[ClusterResourceKind, ResourceRepositoryOpener[Any, Any]]:
        return {
            ClusterResourceKind.DATABASE: self.database,
            ClusterResourceKind.ACL: self.acl,
            ClusterResourceKind.ROLE: self.role,
            ClusterResourceKind.USER: self.user,
        }
