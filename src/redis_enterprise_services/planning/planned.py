from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    acl_step_key,
    role_step_key,
    user_step_key,
)
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec


class UserResourceNaming:
    def __init__(self, *, settings: UserResourcesSettings) -> None:
        self._settings: UserResourcesSettings = settings

    def acl_name(self, *, database_name: str, user_name: str) -> str:
        return self._settings.acl_name_template.format(database=database_name, user=user_name)

    def role_name(self, *, database_name: str, user_name: str) -> str:
        return self._settings.role_name_template.format(database=database_name, user=user_name)


class UserResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    kind: ClusterResourceKind
    name: str
    step_key: str


class UserResources(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    acl: UserResource
    role: UserResource
    user: UserResource

    @property
    def in_creation_order(self) -> list[UserResource]:
        return [self.acl, self.role, self.user]


class PlannedResource(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    resource_type: ClusterResourceKind
    name: str
    uid_step_key: str


def user_resources(*, naming: UserResourceNaming, database_name: str, user_name: str) -> UserResources:
    return UserResources(
        acl=UserResource(
            kind=ClusterResourceKind.ACL,
            name=naming.acl_name(database_name=database_name, user_name=user_name),
            step_key=acl_step_key(user_name=user_name),
        ),
        role=UserResource(
            kind=ClusterResourceKind.ROLE,
            name=naming.role_name(database_name=database_name, user_name=user_name),
            step_key=role_step_key(user_name=user_name),
        ),
        user=UserResource(
            kind=ClusterResourceKind.USER, name=user_name, step_key=user_step_key(user_name=user_name)
        ),
    )


def planned_resources_by_step_key(
    *, spec: DatabaseSpec, resource_naming: UserResourceNaming
) -> dict[str, PlannedResource]:
    database_name: str = spec.database.name
    planned_by_step_key: dict[str, PlannedResource] = {
        DATABASE_STEP_KEY: PlannedResource(
            resource_type=ClusterResourceKind.DATABASE, name=database_name, uid_step_key=DATABASE_STEP_KEY
        ),
    }
    for user in spec.users:
        for resource in user_resources(
            naming=resource_naming, database_name=database_name, user_name=user.name
        ).in_creation_order:
            planned_by_step_key[resource.step_key] = PlannedResource(
                resource_type=resource.kind, name=resource.name, uid_step_key=resource.step_key
            )
    if spec.users:
        planned_by_step_key[PERMISSIONS_STEP_KEY] = PlannedResource(
            resource_type=ClusterResourceKind.PERMISSIONS, name=database_name, uid_step_key=DATABASE_STEP_KEY
        )
    return planned_by_step_key
