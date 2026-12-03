import logging
from http import HTTPMethod

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.databases.snapshot_fields import only_fields
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.resources.cluster_object_body import object_body

DATABASE_FIELDS_SNAPSHOT_ADAPTER: TypeAdapter[DatabaseFieldsSnapshot] = TypeAdapter(
    type=DatabaseFieldsSnapshot
)

logger: logging.Logger = logging.getLogger(name=__name__)


class RestDatabaseFieldsRepository:
    def __init__(self, *, connection: ClusterConnection) -> None:
        self._connection: ClusterConnection = connection

    def read(self, *, uid: int) -> DatabaseFieldsSnapshot:
        response: SuccessfulClusterResponse = self._connection.send(
            call=ClusterCall(method=HTTPMethod.GET, path=DATABASE_API.item_path.format(uid=uid))
        )
        return fields_snapshot(response=response, uid=uid)

    def read_fields(self, *, uid: int, field_names: list[str]) -> DatabaseFieldsSnapshot:
        return only_fields(snapshot=self.read(uid=uid), field_names=field_names)

    def update_fields_if_state_unchanged(
        self, *, uid: int, values: dict[str, JsonValue], cluster_state_id: int
    ) -> dict[str, JsonValue]:
        logger.info(msg=f"updating {sorted(values)} of database {uid}")
        response_body: JsonValue = self._connection.send(
            call=ClusterCall(
                method=HTTPMethod.PUT,
                path=DATABASE_API.item_path.format(uid=uid),
                body=values,
                cluster_state_id=cluster_state_id,
            )
        ).body
        return object_body(body=response_body, message_prefix=f"updated database {uid}, unreadable answer")


def fields_snapshot(*, response: SuccessfulClusterResponse, uid: int) -> DatabaseFieldsSnapshot:
    return parse_cluster_body(
        body={"values": response.body, "cluster_state_id": response.cluster_state_id},
        adapter=DATABASE_FIELDS_SNAPSHOT_ADAPTER,
        message_prefix=f"database {uid} answered with unreadable fields",
    )
