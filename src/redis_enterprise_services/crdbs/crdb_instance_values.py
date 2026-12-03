from pydantic import JsonValue

from redis_enterprise_services.consts.databases import DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST
from redis_enterprise_services.databases.value_comparison import held_values_of, same_values
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, UnrestorableFieldsError

type InstanceValues = dict[int, dict[str, JsonValue]]


def held_instance_values(
    *, current: InstanceValues, new_values: InstanceValues, old_values: InstanceValues
) -> HeldValues:
    return held_values_of(
        holds_new=same_instance_values(current=current, expected=new_values),
        holds_old=same_instance_values(current=current, expected=old_values),
    )


def same_instance_values(*, current: InstanceValues, expected: InstanceValues) -> bool:
    return current.keys() == expected.keys() and all(
        same_values(current=current[instance_id], expected=values) for instance_id, values in expected.items()
    )


def instance_values(*, crdb: Crdb, instance_id: int, names: list[str]) -> dict[str, JsonValue]:
    instance: CrdbInstance | None = next((i for i in crdb.instances if i.id == instance_id), None)
    if instance is None:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} has no instance {instance_id}")
    unrestorable: list[str] = [
        name
        for name in names
        if name not in instance.db_config and name not in DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST
    ]
    if unrestorable:
        raise UnrestorableFieldsError(
            message=f"CRDB {crdb.guid} instance {instance_id} has no {unrestorable}, so an undo could "
            "not put them back"
        )
    return {name: instance.db_config.get(name, []) for name in names}
