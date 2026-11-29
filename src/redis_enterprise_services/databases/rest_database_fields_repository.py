import logging

from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.config.redis_api.redis_api_settings import DatabaseSettings
from redis_enterprise_services.databases.models import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.cluster import HttpMethod
from redis_enterprise_services.resources.cluster_object_body import object_body

DATABASE_FIELDS_SNAPSHOT_ADAPTER: TypeAdapter[DatabaseFieldsSnapshot] = TypeAdapter(
    type=DatabaseFieldsSnapshot
)

logger: logging.Logger = logging.getLogger(name=__name__)


class RestDatabaseFieldsRepository:
    def __init__(self, *, cluster_api_caller: EdgeClusterApiCaller, settings: DatabaseSettings) -> None:
        self._cluster_api_caller: EdgeClusterApiCaller = cluster_api_caller
        self._item_path: str = settings.item_path

    def read(self, *, target: ClusterTarget, uid: int) -> DatabaseFieldsSnapshot:
        response: SuccessfulClusterResponse = self._cluster_api_caller.send(
            target=target, method=HttpMethod.GET, path=self._item_path.format(uid=uid)
        )
        return fields_snapshot(response=response, uid=uid)

    def update_fields_if_state_unchanged(
        self, *, target: ClusterTarget, uid: int, values: dict[str, JsonValue], cluster_state_id: int
    ) -> dict[str, JsonValue]:
        logger.info(msg=f"updating {sorted(values)} of database {uid}")
        response_body: JsonValue = self._cluster_api_caller.send(
            target=target,
            method=HttpMethod.PUT,
            path=self._item_path.format(uid=uid),
            body=values,
            cluster_state_id=cluster_state_id,
        ).body
        return object_body(body=response_body, message_prefix=f"updated database {uid}, unreadable answer")


def fields_snapshot(*, response: SuccessfulClusterResponse, uid: int) -> DatabaseFieldsSnapshot:
    return parse_cluster_body(
        body={"values": response.body, "cluster_state_id": response.cluster_state_id},
        adapter=DATABASE_FIELDS_SNAPSHOT_ADAPTER,
        message_prefix=f"database {uid} answered with unreadable fields",
    )
