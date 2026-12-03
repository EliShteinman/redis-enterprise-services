from pydantic import JsonValue

from redis_enterprise_services.databases.value_comparison import held_values_of, same_values
from redis_enterprise_services.enums.database import HeldValues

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
