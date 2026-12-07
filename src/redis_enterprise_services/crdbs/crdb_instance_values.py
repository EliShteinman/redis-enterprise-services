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
    instance: CrdbInstance = instance_with_id(crdb=crdb, instance_id=instance_id)
    raise_if_unrestorable(crdb_guid=crdb.guid, instance=instance, names=names)
    return {name: instance.db_config.get(name, []) for name in names}


def instance_with_id(*, crdb: Crdb, instance_id: int) -> CrdbInstance:
    instance: CrdbInstance | None = next(
        (instance for instance in crdb.instances if instance.id == instance_id), None
    )
    if not instance:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} has no instance {instance_id}")
    return instance


def raise_if_unrestorable(*, crdb_guid: str, instance: CrdbInstance, names: list[str]) -> None:
    unrestorable: list[str] = [
        name
        for name in names
        if name not in instance.db_config and name not in DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST
    ]
    if unrestorable:
        raise UnrestorableFieldsError(
            message=f"CRDB {crdb_guid} instance {instance.id} has no {unrestorable}, so an undo could "
            "not put them back"
        )
