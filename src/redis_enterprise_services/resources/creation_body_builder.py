from typing import Protocol

from pydantic import JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.role_creation_body import RoleCreationBody, RoleDatabaseScope
from redis_enterprise_services.resources.models import NamedSpec, NewRole


class CreationBodyBuilder[TSpec: NamedSpec](Protocol):
    def __call__(self, *, spec: TSpec, cluster: ClusterAddress) -> dict[str, JsonValue]: ...


def spec_creation_body(*, spec: NamedSpec, cluster: ClusterAddress) -> dict[str, JsonValue]:
    return spec.model_dump()


def role_creation_body(*, spec: NewRole, cluster: ClusterAddress) -> dict[str, JsonValue]:
    return RoleCreationBody(
        name=spec.name,
        management=spec.management,
        database_scopes=[RoleDatabaseScope(database_uids=[str(uid) for uid in spec.database_uids])],
    ).model_dump(mode="json", by_alias=True)
