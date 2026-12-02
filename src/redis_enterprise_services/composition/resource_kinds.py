from typing import Any

from redis_enterprise_services.consts.resource_apis import ACL_API, DATABASE_API, ROLE_API, USER_API
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.models.database_tag import DatabaseTag
from redis_enterprise_services.resources.creation_body_builder import role_creation_body, spec_creation_body
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind


class ResourceKinds:
    def __init__(self, *, default_tags: list[DatabaseTag]) -> None:
        self.database: ResourceKind[DatabaseToCreate] = ResourceKind(
            api=DATABASE_API, build_body=DatabaseCreationBodyBuilder(default_tags=default_tags)
        )
        self.acl: ResourceKind[NewAcl] = ResourceKind(api=ACL_API, build_body=spec_creation_body)
        self.role: ResourceKind[NewRole] = ResourceKind(api=ROLE_API, build_body=role_creation_body)
        self.user: ResourceKind[NewUser] = ResourceKind(api=USER_API, build_body=spec_creation_body)

    def by_cluster_resource_kind(self) -> dict[ClusterResourceKind, ResourceKind[Any]]:
        return {
            ClusterResourceKind.DATABASE: self.database,
            ClusterResourceKind.ACL: self.acl,
            ClusterResourceKind.ROLE: self.role,
            ClusterResourceKind.USER: self.user,
        }
