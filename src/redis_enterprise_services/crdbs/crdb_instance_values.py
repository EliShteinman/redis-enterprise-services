from redis_enterprise_services.databases.value_comparison import held_values_of
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import InstanceValues
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, UnrestorableFieldsError


def held_instance_values(
    *, current: InstanceValues, new_values: InstanceValues, old_values: InstanceValues
) -> HeldValues:
    return held_values_of(
        holds_new=same_instance_values(current=current, expected=new_values),
        holds_old=same_instance_values(current=current, expected=old_values),
    )


def same_instance_values(*, current: InstanceValues, expected: InstanceValues) -> bool:
    return current.keys() == expected.keys() and all(
        current[instance_id].with_sorted_permissions() == values.with_sorted_permissions()
        for instance_id, values in expected.items()
    )


def instance_values(*, crdb: Crdb, instance_id: int, names: list[str]) -> DatabaseFields:
    instance: CrdbInstance = instance_with_id(crdb=crdb, instance_id=instance_id)
    held: DatabaseFields = instance.db_config.with_missing_permissions_as_empty().with_only_fields(
        names=names
    )
    raise_if_unrestorable(crdb_guid=crdb.guid, instance_id=instance_id, held=held, names=names)
    return held


def instance_with_id(*, crdb: Crdb, instance_id: int) -> CrdbInstance:
    instance: CrdbInstance | None = next(
        (instance for instance in crdb.instances if instance.id == instance_id), None
    )
    if not instance:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} has no instance {instance_id}")
    return instance


def raise_if_unrestorable(
    *, crdb_guid: str, instance_id: int, held: DatabaseFields, names: list[str]
) -> None:
    unrestorable: set[str] = set(names).difference(held.filled_field_names())
    if unrestorable:
        raise UnrestorableFieldsError(
            message=f"CRDB {crdb_guid} instance {instance_id} has no {sorted(unrestorable)}, "
            "so an undo could not put them back"
        )
