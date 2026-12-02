from redis_enterprise_services.models.resource_api import ResourceApi
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.resources.models import NamedSpec


class ResourceKind[TSpec: NamedSpec]:
    def __init__(self, *, api: ResourceApi, build_body: CreationBodyBuilder[TSpec]) -> None:
        self.api: ResourceApi = api
        self.build_body: CreationBodyBuilder[TSpec] = build_body
