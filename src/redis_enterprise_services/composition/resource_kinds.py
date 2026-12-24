from redis_enterprise_services.consts.resource_apis import ACL_API, DATABASE_API, ROLE_API, USER_API
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.stored_objects import (
    StoredAcl,
    StoredDatabase,
    StoredRole,
    StoredUser,
)
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.models.database_tag import DatabaseTag
from redis_enterprise_services.resources.creation_body_builder import role_creation_body, spec_creation_body
from redis_enterprise_services.resources.models import NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind


class ResourceKinds:
    def __init__(self, *, default_tags: list[DatabaseTag]) -> None:
        self.database_body_builder: DatabaseCreationBodyBuilder = DatabaseCreationBodyBuilder(
            default_tags=default_tags
        )
        self.database: ResourceKind[DatabaseToCreate, StoredDatabase] = ResourceKind(
            name=ClusterResourceKind.DATABASE,
            api=DATABASE_API,
            build_body=self.database_body_builder,
            object_type=StoredDatabase,
        )
        self.acl: ResourceKind[NewAcl, StoredAcl] = ResourceKind(
            name=ClusterResourceKind.ACL, api=ACL_API, build_body=spec_creation_body, object_type=StoredAcl
        )
        self.role: ResourceKind[NewRole, StoredRole] = ResourceKind(
            name=ClusterResourceKind.ROLE, api=ROLE_API, build_body=role_creation_body, object_type=StoredRole
        )
        self.user: ResourceKind[NewUser, StoredUser] = ResourceKind(
            name=ClusterResourceKind.USER, api=USER_API, build_body=spec_creation_body, object_type=StoredUser
        )
