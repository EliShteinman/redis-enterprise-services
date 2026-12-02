import logging
from http import HTTPMethod

from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import fields_query_string, parse_cluster_body, string_field
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.consts.cluster_api import ACTION_UID_FIELD, NAME_FIELD
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    ClusterObject,
    CreatedResource,
    DeletionStarted,
    NamedResource,
)
from redis_enterprise_services.exceptions.cluster import DuplicateResourceNameError
from redis_enterprise_services.models.resource_api import ResourceApi
from redis_enterprise_services.resources.cluster_object_body import cluster_object, without_fields
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.resources.models import NamedSpec

OBJECT_LIST_ADAPTER: TypeAdapter[list[JsonValue]] = TypeAdapter(
    type=list[JsonValue], config=ConfigDict(hide_input_in_errors=True)
)

logger: logging.Logger = logging.getLogger(name=__name__)


class RestResourceRepository[TSpec: NamedSpec]:
    def __init__(
        self,
        *,
        cluster_api_caller: EdgeClusterApiCaller,
        api: ResourceApi,
        build_body: CreationBodyBuilder[TSpec],
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._api: ResourceApi = api
        self._build_body: CreationBodyBuilder[TSpec] = build_body

    def start_creation(self, *, target: ClusterTarget, spec: TSpec) -> CreatedResource:
        creation_body: dict[str, JsonValue] = self._build_body(spec=spec, cluster=target.address)
        logger.info(msg=f"creating {self._api.collection_path} {creation_body.get(NAME_FIELD)}")
        response_body: JsonValue = self._cluster_api_caller.send(
            target=target, method=HTTPMethod.POST, path=self._api.collection_path, body=creation_body
        ).body
        return created_resource(
            response_body=response_body,
            subject=f"created {creation_body.get(NAME_FIELD)}",
            action_uid=string_field(body=response_body, name=ACTION_UID_FIELD),
        )

    def start_deletion(self, *, target: ClusterTarget, uid: int) -> DeletionStarted:
        path: str = self._api.item_path.format(uid=uid)
        logger.info(msg=f"deleting {path}")
        response_body: JsonValue = self._cluster_api_caller.send(
            target=target, method=HTTPMethod.DELETE, path=path
        ).body
        return DeletionStarted(action_uid=string_field(body=response_body, name=ACTION_UID_FIELD))

    def read_created(self, *, target: ClusterTarget, uid: int) -> CreatedResource:
        path: str = self._api.item_path.format(uid=uid)
        response_body: JsonValue = self._cluster_api_caller.send(
            target=target, method=HTTPMethod.GET, path=path
        ).body
        return created_resource(response_body=response_body, subject=f"read {path}", action_uid=None)

    def list_objects(self, *, target: ClusterTarget) -> list[ClusterObject]:
        response_body: JsonValue = self._cluster_api_caller.send(
            target=target,
            method=HTTPMethod.GET,
            path=self._api.collection_path,
            query_string=fields_query_string(field_names=list(self._api.list_fields))
            if self._api.list_fields
            else None,
        ).body
        listed: list[JsonValue] = parse_cluster_body(
            body=response_body,
            adapter=OBJECT_LIST_ADAPTER,
            message_prefix=f"cannot read {self._api.collection_path}, fields",
        )
        return [
            cluster_object(body=body, subject=f"listed {self._api.collection_path}[{index}]")
            for index, body in enumerate(listed)
        ]

    def find_by_name(self, *, target: ClusterTarget, name: str) -> list[ClusterObject]:
        return [found for found in self.list_objects(target=target) if found.name == name]

    def missing_fields(self, *, target: ClusterTarget, spec: TSpec, created: CreatedResource) -> list[str]:
        sent: dict[str, JsonValue] = self._build_body(spec=spec, cluster=target.address)
        return sorted(
            name
            for name in sent
            if name not in self._api.unreturned_fields and created.fields.get(name) is None
        )

    def without_secrets(self, *, created: CreatedResource) -> CreatedResource:
        return created.model_copy(
            update={"fields": without_fields(fields=created.fields, names=self._api.secret_fields)}
        )


def created_resource(*, response_body: JsonValue, subject: str, action_uid: str | None) -> CreatedResource:
    found: ClusterObject = cluster_object(body=response_body, subject=subject)
    return CreatedResource(uid=found.uid, name=found.name, fields=found.fields, action_uid=action_uid)


def only_one_named[TResource: NamedResource](*, found: list[TResource], name: str) -> TResource | None:
    if not found:
        return None
    if len(found) > 1:
        uids: list[int] = [resource.uid for resource in found]
        raise DuplicateResourceNameError(message=f"{len(found)} resources named {name}: {uids}")
    return found[0]
