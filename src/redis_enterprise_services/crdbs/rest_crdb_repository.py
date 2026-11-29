import logging
from uuid import UUID

from pydantic import ConfigDict, JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body, required_string_field
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbSettings
from redis_enterprise_services.crdbs.models import Crdb, NamedCrdb, crdb_creation_body, instances_change
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.cluster import HttpMethod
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
        cluster_api_caller: EdgeClusterApiCaller,
        database_body_builder: CreationBodyBuilder[NewDatabase],
        settings: CrdbSettings,
    ) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._database_body_builder: CreationBodyBuilder[NewDatabase] = database_body_builder
        self._settings: CrdbSettings = settings

    def start_creation(
        self,
        *,
        coordinator: ClusterTarget,
        members: list[ClusterTarget],
        database: NewDatabase,
        settings: CrdbCreationSettings,
        task_id: str,
    ) -> None:
        self._send_task(
            target=coordinator,
            method=HttpMethod.POST,
            path=self._settings.collection_path,
            body=crdb_creation_body(
                name=database.name,
                default_db_config=self._database_body_builder(spec=database, cluster=coordinator),
                members=members,
                settings=settings,
            ).model_dump(mode="json"),
            task_id=task_id,
        )

    def read(self, *, target: ClusterTarget, guid: str) -> Crdb:
        body: JsonValue = self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=self._item_path(guid=guid)
        ).body
        return parse_cluster_body(
            body=body, adapter=CRDB, message_prefix=f"CRDB {guid} came back unreadable at"
        )

    def ensure_exists(self, *, target: ClusterTarget, guid: str) -> None:
        self._cluster_api_caller.send(target=target, method=HttpMethod.GET, path=self._item_path(guid=guid))

    def list_crdb_names(self, *, target: ClusterTarget) -> set[str]:
        named: list[NamedCrdb] = parse_cluster_body(
            body=self._listed(target=target),
            adapter=NAMED_CRDB_LIST,
            message_prefix="the CRDB list came back without readable names at",
        )
        return {crdb.name for crdb in named}

    def _listed(self, *, target: ClusterTarget) -> JsonValue:
        body: JsonValue = self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=self._settings.collection_path
        ).body
        if not isinstance(body, dict) or self._settings.list_field not in body:
            raise UnreadableClusterResponseError(
                message=f"the CRDB list came back without {self._settings.list_field}"
            )
        return body[self._settings.list_field]

    def start_update(
        self, *, target: ClusterTarget, guid: str, changes: dict[str, JsonValue], task_id: str
    ) -> None:
        self._send_task(
            target=target,
            method=HttpMethod.PATCH,
            path=self._item_path(guid=guid),
            body=changes,
            task_id=task_id,
        )

    def start_instances_update(
        self,
        *,
        target: ClusterTarget,
        guid: str,
        values_by_instance: dict[int, dict[str, JsonValue]],
        task_id: str,
    ) -> None:
        self.start_update(
            target=target,
            guid=guid,
            changes=instances_change(values_by_instance=values_by_instance).model_dump(mode="json"),
            task_id=task_id,
        )

    def start_deletion(self, *, target: ClusterTarget, guid: str, task_id: str) -> None:
        self._send_task(
            target=target,
            method=HttpMethod.DELETE,
            path=self._item_path(guid=guid),
            body=None,
            task_id=task_id,
        )

    def _send_task(
        self, *, target: ClusterTarget, method: HttpMethod, path: str, body: JsonValue | None, task_id: str
    ) -> None:
        logger.info(msg=f"{method} {path} on {target.api_url} as CRDB task {task_id}")
        answer: JsonValue = self._cluster_api_caller.send(
            target=target,
            method=method,
            path=path,
            body=body,
            crdb_task_id=task_id,
            result_ttl=self._settings.task.result_ttl,
        ).body
        self._reject_another_task_id(answer=answer, task_id=task_id, target=target)

    def _reject_another_task_id(self, *, answer: JsonValue, task_id: str, target: ClusterTarget) -> None:
        answered_id: str = required_string_field(
            body=answer,
            name=self._settings.task.id_field,
            missing_message=f"CRDB task {task_id} was started without a task id at {target.api_url}",
        )
        if not same_task_id(answered_id=answered_id, task_id=task_id):
            raise CrdbTaskIdMismatchError(
                message=f"CRDB task {task_id} was started as task {answered_id} at {target.api_url}"
            )

    def _item_path(self, *, guid: str) -> str:
        return self._settings.item_path.format(uid=guid)


def same_task_id(*, answered_id: str, task_id: str) -> bool:
    try:
        return UUID(answered_id) == UUID(task_id)
    except ValueError:
        return answered_id == task_id
