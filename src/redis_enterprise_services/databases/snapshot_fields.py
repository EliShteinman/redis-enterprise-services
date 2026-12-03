from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.resources.cluster_object_body import without_fields


def snapshot_without_fields(
    *, snapshot: DatabaseFieldsSnapshot, names: frozenset[str]
) -> DatabaseFieldsSnapshot:
    return snapshot.model_copy(update={"values": without_fields(fields=snapshot.values, names=names)})


def only_fields(*, snapshot: DatabaseFieldsSnapshot, field_names: list[str]) -> DatabaseFieldsSnapshot:
    return DatabaseFieldsSnapshot(
        values={name: snapshot.values[name] for name in field_names if name in snapshot.values},
        cluster_state_id=snapshot.cluster_state_id,
    )
