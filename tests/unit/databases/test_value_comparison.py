from redis_enterprise_services.databases.value_comparison import fields_not_holding, held_values, same_values
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.models.database_values import ShardKeyRegex
from redis_enterprise_services.models.role_permission import RolePermission

FIRST: RolePermission = RolePermission(role_uid=1, redis_acl_uid=2)
SECOND: RolePermission = RolePermission(role_uid=3, redis_acl_uid=4)


def test_values_equal_to_both_the_new_and_the_old_are_held_as_both() -> None:
    values: DatabaseFields = DatabaseFields(memory_size=100)

    assert held_values(current=values, new_values=values, old_values=values) is HeldValues.BOTH


def test_permissions_returned_in_another_order_are_the_same() -> None:
    assert same_values(
        current=DatabaseFields(roles_permissions=[SECOND, FIRST]),
        expected=DatabaseFields(roles_permissions=[FIRST, SECOND]),
    )


def test_a_list_whose_order_matters_is_not_the_same_in_another_order() -> None:
    rules: list[ShardKeyRegex] = [ShardKeyRegex(regex="a"), ShardKeyRegex(regex="b")]

    assert not same_values(
        current=DatabaseFields(shard_key_regex=rules[::-1]), expected=DatabaseFields(shard_key_regex=rules)
    )


def test_permissions_set_earlier_must_be_on_the_database_in_any_order() -> None:
    held: DatabaseFields = DatabaseFields(uid=7, roles_permissions=[SECOND, FIRST])

    assert fields_not_holding(current=held, expected=DatabaseFields(roles_permissions=[FIRST, SECOND])) == []


def test_a_missing_permission_is_reported() -> None:
    assert fields_not_holding(
        current=DatabaseFields(roles_permissions=[]), expected=DatabaseFields(roles_permissions=[FIRST])
    ) == ["roles_permissions"]
