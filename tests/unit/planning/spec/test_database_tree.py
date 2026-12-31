import pytest
from pydantic import ValidationError

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree

USER: UserTree = UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)


def test_a_user_named_twice_is_refused() -> None:
    with pytest.raises(expected_exception=ValidationError):
        DatabaseTree(db_uid=7, name="orders", permissions=[USER, USER])
