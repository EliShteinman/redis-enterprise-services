from typing import Protocol

from pydantic import BaseModel

from redis_enterprise_services.dtos.cluster.role_creation_body import RoleCreationBody, RoleDatabaseScope
from redis_enterprise_services.resources.models import NamedSpec, NewRole


class CreationBodyBuilder[TSpec: NamedSpec](Protocol):
    def __call__(self, *, spec: TSpec) -> BaseModel: ...


def spec_creation_body(*, spec: NamedSpec) -> NamedSpec:
    return spec


def role_creation_body(*, spec: NewRole) -> RoleCreationBody:
    return RoleCreationBody(
        name=spec.name,
        management=spec.management,
        database_scopes=[RoleDatabaseScope(database_uids=[str(uid) for uid in spec.database_uids])],
    )
