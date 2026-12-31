import logging
from http import HTTPMethod
from operator import is_none

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import fields_query_string, parse_cluster_body
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    ActionStarted,
    CreatedResource,
    NamedResource,
)
from redis_enterprise_services.exceptions.cluster import DuplicateResourceNameError
from redis_enterprise_services.models.resource_api import ResourceApi
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.resources.models import NamedSpec
from redis_enterprise_services.resources.resource_kind import ResourceKind

OBJECT_LIST_ADAPTER: TypeAdapter[list[JsonValue]] = TypeAdapter(
    type=list[JsonValue], config=ConfigDict(hide_input_in_errors=True)
)

logger: logging.Logger = logging.getLogger(name=__name__)


class RestResourceRepository[TSpec: NamedSpec, TObject: NamedResource]:
    def __init__(self, *, connection: ClusterConnection, kind: ResourceKind[TSpec, TObject]) -> None:
        self._connection: ClusterConnection = connection
        self._api: ResourceApi = kind.api
        self._build_body: CreationBodyBuilder[TSpec] = kind.build_body
        self._object_adapter: TypeAdapter[TObject] = TypeAdapter(type=kind.object_type)

    def start_creation(self, *, spec: TSpec) -> CreatedResource[TObject]:
        logger.info(msg=f"creating {self._api.collection_path} {spec.name}")
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(
                method=HTTPMethod.POST, path=self._api.collection_path, body=self._sent_body(spec=spec)
            )
        ).body
        return self._created_resource(
            response_body=response_body,
            subject=f"created {spec.name}",
            action_uid=ActionStarted.model_validate(obj=response_body).action_uid,
        )

    def start_deletion(self, *, uid: int) -> ActionStarted:
        path: str = self._api.item_path.format(uid=uid)
        logger.info(msg=f"deleting {path}")
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.DELETE, path=path)
        ).body
        return ActionStarted.model_validate(obj=response_body)

    def start_update(self, *, uid: int, change: BaseModel) -> ActionStarted:
        path: str = self._api.item_path.format(uid=uid)
        logger.info(msg=f"updating {sorted(type(change).model_fields)} of {path}")
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.PUT, path=path, body=change.model_dump(mode="json"))
        ).body
        return ActionStarted.model_validate(obj=response_body)

    def read(self, *, uid: int) -> CreatedResource[TObject]:
        path: str = self._api.item_path.format(uid=uid)
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=path)
        ).body
        return self._created_resource(response_body=response_body, subject=f"read {path}", action_uid=None)

    def list_objects(self) -> list[TObject]:
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(
                method=HTTPMethod.GET, path=self._api.collection_path, query_string=self._list_query_string()
            )
        ).body
        listed: list[JsonValue] = parse_cluster_body(
            body=response_body,
            adapter=OBJECT_LIST_ADAPTER,
            message_prefix=f"cannot read {self._api.collection_path}, fields",
        )
        return [
            self._stored_object(body=body, subject=f"listed {self._api.collection_path}[{index}]")
            for index, body in enumerate(listed)
        ]

    def find_by_name(self, *, name: str) -> list[TObject]:
        return [found for found in self.list_objects() if found.name == name]

    def missing_fields(self, *, spec: TSpec, created: CreatedResource[TObject]) -> list[str]:
        sent: set[str] = set(self._sent_body(spec=spec))
        return sorted(name for name, value in created.fields if name in sent and is_none(value))

    def _sent_body(self, *, spec: TSpec) -> dict[str, JsonValue]:
        return self._build_body(spec=spec).model_dump(mode="json", by_alias=True, exclude_none=True)

    def _stored_object(self, *, body: JsonValue, subject: str) -> TObject:
        return parse_cluster_body(
            body=body,
            adapter=self._object_adapter,
            message_prefix=f"{subject}, unreadable response fields",
        )

    def _created_resource(
        self, *, response_body: JsonValue, subject: str, action_uid: str | None
    ) -> CreatedResource[TObject]:
        stored: TObject = self._stored_object(body=response_body, subject=subject)
        return CreatedResource(uid=stored.uid, name=stored.name, fields=stored, action_uid=action_uid)

    def _list_query_string(self) -> str | None:
        if not self._api.list_fields:
            return None
        return fields_query_string(field_names=list(self._api.list_fields))


def only_one_named[TResource: NamedResource](*, found: list[TResource], name: str) -> TResource | None:
    match found:
        case []:
            return None
        case [only_resource]:
            return only_resource
        case _:
            uids: list[int] = [resource.uid for resource in found]
            raise DuplicateResourceNameError(message=f"{len(found)} resources named {name}: {uids}")
