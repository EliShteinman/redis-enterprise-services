import logging
from http import HTTPMethod
from uuid import UUID

from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body, required_string_field
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.consts.crdbs import (
    CRDB_COLLECTION_PATH,
    CRDB_ITEM_PATH,
    CRDB_LIST_FIELD,
    CRDB_MEMBERSHIP_PATH,
    CRDB_TASK_ID_FIELD,
)
from redis_enterprise_services.crdbs.crdb_request_bodies import (
    crdb_creation_body,
    instance_addition_body,
    instance_removal_body,
)
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.crdb_bodies import (
    Crdb,
    CrdbSettingsChange,
    NamedCrdb,
    instances_change,
)
from redis_enterprise_services.exceptions.cluster import (
    CrdbTaskIdMismatchError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder

logger: logging.Logger = logging.getLogger(name=__name__)

CRDB: TypeAdapter[Crdb] = TypeAdapter(Crdb)
NAMED_CRDB_LIST: TypeAdapter[list[NamedCrdb]] = TypeAdapter(
    list[NamedCrdb], config=ConfigDict(hide_input_in_errors=True)
)


class RestCrdbRepository:
    def __init__(
        self,
        *,
        connection: ClusterConnection,
        connections: ClusterConnections,
        database_body_builder: CreationBodyBuilder[DatabaseToCreate],
        task_settings: CrdbTaskSettings,
    ) -> None:
        self._connection: ClusterConnection = connection
        self._connections: ClusterConnections = connections
        self._database_body_builder: CreationBodyBuilder[DatabaseToCreate] = database_body_builder
        self._task_settings: CrdbTaskSettings = task_settings

    def start_creation(
        self,
        *,
        members: list[ClusterAddress],
        database: DatabaseToCreate,
        settings: CrdbCreationSettings,
        task_id: str,
    ) -> None:
        self._send_task(
            method=HTTPMethod.POST,
            path=CRDB_COLLECTION_PATH,
            body=crdb_creation_body(
                name=database.name,
                default_db_config=self._database_body_builder(spec=database),
                members=[self._connections.open(address=member).target for member in members],
                settings=settings,
            ).model_dump(mode="json"),
            task_id=task_id,
        )

    def read(self, *, guid: str) -> Crdb:
        body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=crdb_item_path(guid=guid))
        ).body
        return parse_cluster_body(
            body=body, adapter=CRDB, message_prefix=f"CRDB {guid} came back unreadable at"
        )

    def raise_if_missing(self, *, guid: str) -> None:
        self._connection.send(call=ClusterCall(method=HTTPMethod.GET, path=crdb_item_path(guid=guid)))

    def list_crdb_names(self) -> set[str]:
        named: list[NamedCrdb] = parse_cluster_body(
            body=self._crdb_list(),
            adapter=NAMED_CRDB_LIST,
            message_prefix="the CRDB list came back without readable names at",
        )
        return {crdb.name for crdb in named}

    def start_update(self, *, guid: str, changes: dict[str, JsonValue], task_id: str) -> None:
        self._send_task(
            method=HTTPMethod.PATCH, path=crdb_item_path(guid=guid), body=changes, task_id=task_id
        )

    def start_instances_update(
        self, *, guid: str, values_by_instance: dict[int, dict[str, JsonValue]], task_id: str
    ) -> None:
        self.start_update(
            guid=guid,
            changes=instances_change(values_by_instance=values_by_instance).model_dump(mode="json"),
            task_id=task_id,
        )

    def start_settings_update(self, *, guid: str, change: CrdbSettingsChange, task_id: str) -> None:
        self.start_update(
            guid=guid, changes=change.model_dump(mode="json", exclude_none=True), task_id=task_id
        )

    def start_instance_addition(
        self, *, guid: str, member: ClusterAddress, compression: int, task_id: str
    ) -> None:
        self._send_task(
            method=HTTPMethod.POST,
            path=CRDB_MEMBERSHIP_PATH.format(uid=guid),
            body=instance_addition_body(
                member=self._connections.open(address=member).target, compression=compression
            ).model_dump(mode="json"),
            task_id=task_id,
        )

    def start_instance_removal(self, *, guid: str, instance_id: int, task_id: str) -> None:
        self._send_task(
            method=HTTPMethod.POST,
            path=CRDB_MEMBERSHIP_PATH.format(uid=guid),
            body=instance_removal_body(instance_id=instance_id).model_dump(mode="json"),
            task_id=task_id,
        )

    def start_deletion(self, *, guid: str, task_id: str) -> None:
        self._send_task(method=HTTPMethod.DELETE, path=crdb_item_path(guid=guid), body=None, task_id=task_id)

    def _crdb_list(self) -> JsonValue:
        body: JsonValue = self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=CRDB_COLLECTION_PATH)
        ).body
        if not isinstance(body, dict) or CRDB_LIST_FIELD not in body:
            raise UnreadableClusterResponseError(message=f"the CRDB list came back without {CRDB_LIST_FIELD}")
        return body[CRDB_LIST_FIELD]

    def _send_task(self, *, method: HTTPMethod, path: str, body: JsonValue | None, task_id: str) -> None:
        logger.info(msg=f"{method} {path} on {self._connection.api_url} as CRDB task {task_id}")
        answer: JsonValue = self._connection.send(
            call=ClusterCall(
                method=method,
                path=path,
                body=body,
                crdb_task_id=task_id,
                result_ttl=self._task_settings.result_ttl,
            )
        ).body
        self._reject_another_task_id(answer=answer, task_id=task_id)

    def _reject_another_task_id(self, *, answer: JsonValue, task_id: str) -> None:
        api_url: str = self._connection.api_url
        answered_id: str = required_string_field(
            body=answer,
            name=CRDB_TASK_ID_FIELD,
            missing_message=f"CRDB task {task_id} was started without a task id at {api_url}",
        )
        if not same_task_id(answered_id=answered_id, task_id=task_id):
            raise CrdbTaskIdMismatchError(
                message=f"CRDB task {task_id} was started as task {answered_id} at {api_url}"
            )


def crdb_item_path(*, guid: str) -> str:
    return CRDB_ITEM_PATH.format(uid=guid)


def same_task_id(*, answered_id: str, task_id: str) -> bool:
    try:
        return UUID(answered_id) == UUID(task_id)
    except ValueError:
        return answered_id == task_id
