from redis_enterprise_services.dtos.cluster.cluster_objects import NamedResource
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.models.resource_api import ResourceApi
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.resources.models import NamedSpec


class ResourceKind[TSpec: NamedSpec, TObject: NamedResource]:
    def __init__(
        self,
        *,
        name: ClusterResourceKind,
        api: ResourceApi,
        build_body: CreationBodyBuilder[TSpec],
        object_type: type[TObject],
    ) -> None:
        self.name: ClusterResourceKind = name
        self.api: ResourceApi = api
        self.build_body: CreationBodyBuilder[TSpec] = build_body
        self.object_type: type[TObject] = object_type
