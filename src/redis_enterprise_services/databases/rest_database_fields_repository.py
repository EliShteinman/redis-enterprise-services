import logging
from http import HTTPMethod

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.consts.resource_apis import CLUSTER_DATABASE_UPGRADE_PATH, DATABASE_API
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted
from redis_enterprise_services.dtos.cluster.crdb_site_database import CrdbSiteDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.cluster.version_upgrade_body import VersionUpgradeBody

DATABASE_FIELDS_ADAPTER: TypeAdapter[DatabaseFields] = TypeAdapter(type=DatabaseFields)
CRDB_SITE_DATABASE_ADAPTER: TypeAdapter[CrdbSiteDatabase] = TypeAdapter(type=CrdbSiteDatabase)
DATABASE_FIELDS_SNAPSHOT_ADAPTER: TypeAdapter[DatabaseFieldsSnapshot] = TypeAdapter(
    type=DatabaseFieldsSnapshot
)

logger: logging.Logger = logging.getLogger(name=__name__)


class RestDatabaseFieldsRepository:
    def __init__(self, *, connection: ClusterConnection) -> None:
        self._connection: ClusterConnection = connection

    def read(self, *, uid: int) -> DatabaseFieldsSnapshot:
        return fields_snapshot(response=self._answer_about(uid=uid), uid=uid)

    def read_crdb_site_database(self, *, uid: int) -> CrdbSiteDatabase:
        return parse_cluster_body(
            body=self._answer_about(uid=uid).body,
            adapter=CRDB_SITE_DATABASE_ADAPTER,
            message_prefix=unreadable_fields_message(uid=uid),
        )

    def read_fields(self, *, uid: int, field_names: list[str]) -> DatabaseFieldsSnapshot:
        whole: DatabaseFieldsSnapshot = self.read(uid=uid)
        return whole.model_copy(update={"values": whole.values.with_only_fields(names=field_names)})

    def update_fields_if_state_unchanged(
        self, *, uid: int, values: DatabaseFields, cluster_state_id: int
    ) -> DatabaseFields:
        logger.info(msg=f"updating {sorted(values.filled_field_names())} of database {uid}")
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(
                method=HTTPMethod.PUT,
                path=DATABASE_API.item_path.format(uid=uid),
                body=values.model_dump(mode="json", exclude_none=True),
                cluster_state_id=cluster_state_id,
            )
        ).body
        return parse_cluster_body(
            body=response_body,
            adapter=DATABASE_FIELDS_ADAPTER,
            message_prefix=f"updated database {uid}, unreadable answer",
        )

    def start_upgrade(self, *, uid: int, version: str) -> ActionStarted:
        logger.info(msg=f"upgrading database {uid} to Redis {version}")
        response: SuccessfulClusterResponse = self._connection.send(
            call=ClusterCall(
                method=HTTPMethod.POST,
                path=CLUSTER_DATABASE_UPGRADE_PATH.format(uid=uid),
                body=VersionUpgradeBody(redis_version=version).model_dump(mode="json"),
            )
        )
        return ActionStarted.model_validate(obj=response.body)

    def _answer_about(self, *, uid: int) -> SuccessfulClusterResponse:
        return self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=DATABASE_API.item_path.format(uid=uid))
        )


def fields_snapshot(*, response: SuccessfulClusterResponse, uid: int) -> DatabaseFieldsSnapshot:
    return parse_cluster_body(
        body={"values": response.body, "cluster_state_id": response.cluster_state_id},
        adapter=DATABASE_FIELDS_SNAPSHOT_ADAPTER,
        message_prefix=unreadable_fields_message(uid=uid),
    )


def unreadable_fields_message(*, uid: int) -> str:
    return f"database {uid} answered with unreadable fields"
