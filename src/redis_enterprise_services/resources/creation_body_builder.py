from typing import Protocol

from pydantic import JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.resource_apis import ROLE_DATABASE_RESOURCE_TYPE
from redis_enterprise_services.resources.models import NamedSpec, NewRole, RoleCreationBody, RoleResourceScope


class CreationBodyBuilder[TSpec: NamedSpec](Protocol):
    def __call__(self, *, spec: TSpec, cluster: ClusterAddress) -> dict[str, JsonValue]: ...


def spec_creation_body(*, spec: NamedSpec, cluster: ClusterAddress) -> dict[str, JsonValue]:
    return spec.model_dump()


def role_creation_body(*, spec: NewRole, cluster: ClusterAddress) -> dict[str, JsonValue]:
    return RoleCreationBody(
        name=spec.name,
        management=spec.management,
        resources=[
            RoleResourceScope(type=ROLE_DATABASE_RESOURCE_TYPE, uids=[str(uid) for uid in spec.database_uids])
        ],
    ).model_dump()
