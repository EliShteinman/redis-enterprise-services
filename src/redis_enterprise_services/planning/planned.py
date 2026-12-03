from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    acl_step_key,
    role_step_key,
    user_step_key,
)
from redis_enterprise_services.planning.site import SINGLE_SITE_KEYS, SiteKeys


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

    def in_creation_order(self) -> list[UserResource]:
        return [self.acl, self.role, self.user]


def user_resources(
    *, naming: UserResourceNaming, database_name: str, user_name: str, keys: SiteKeys = SINGLE_SITE_KEYS
) -> UserResources:
    return UserResources(
        acl=UserResource(
            kind=ClusterResourceKind.ACL,
            name=naming.acl_name(database_name=database_name, user_name=user_name),
            step_key=keys.of(step_key=acl_step_key(user_name=user_name)),
        ),
        role=UserResource(
            kind=ClusterResourceKind.ROLE,
            name=naming.role_name(database_name=database_name, user_name=user_name),
            step_key=keys.of(step_key=role_step_key(user_name=user_name)),
        ),
        user=UserResource(
            kind=ClusterResourceKind.USER,
            name=user_name,
            step_key=keys.of(step_key=user_step_key(user_name=user_name)),
        ),
    )
