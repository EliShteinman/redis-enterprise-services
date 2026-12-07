from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.new_database import SHARDING_FIELD, SHARDS_COUNT_FIELD
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_defaults import DATA_PERSISTENCE_FIELD
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.update.settings_changes import (
    CurrentSettings,
    ensure_reachable_changes,
)

CURRENT_SETTINGS_ADAPTER: TypeAdapter[CurrentSettings] = TypeAdapter(type=CurrentSettings)
LAYOUT_FIELDS: frozenset[str] = frozenset({DATA_PERSISTENCE_FIELD, SHARDING_FIELD, SHARDS_COUNT_FIELD})


class DatabaseSettingsCheck:
    def __init__(self, *, database_fields: DatabaseFieldsRepositoryOpener) -> None:
        self._database_fields: DatabaseFieldsRepositoryOpener = database_fields

    def ensure_reachable(
        self, *, address: ClusterAddress, tree: DatabaseTree, changes: DatabaseChanges
    ) -> None:
        current: CurrentSettings = self._current_settings(address=address, uid=tree.db_uid, changes=changes)
        ensure_reachable_changes(database_name=tree.name, current=current, changes=changes)

    def _current_settings(
        self, *, address: ClusterAddress, uid: int, changes: DatabaseChanges
    ) -> CurrentSettings:
        snapshot: DatabaseFieldsSnapshot = self._database_fields.open(address=address).read_fields(
            uid=uid, field_names=sorted({*changes.requested_values, *LAYOUT_FIELDS})
        )
        return current_settings_of(uid=uid, values=snapshot.values)


def current_settings_of(*, uid: int, values: dict[str, JsonValue]) -> CurrentSettings:
    return parse_cluster_body(
        body={**values, "values": values},
        adapter=CURRENT_SETTINGS_ADAPTER,
        message_prefix=f"database {uid} answered without readable settings",
    )
