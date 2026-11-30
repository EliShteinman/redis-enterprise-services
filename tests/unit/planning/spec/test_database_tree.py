import pytest
from pydantic import BaseModel, JsonValue, ValidationError

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, SiteTree, UserTree

USER: JsonValue = UserTree(
    user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9
).model_dump(mode="json")


@pytest.mark.parametrize(
    argnames=("tree_type", "tree"),
    argvalues=[
        pytest.param(DatabaseTree, {"db_uid": 7, "name": "orders"}, id="database"),
        pytest.param(SiteTree, {"cluster": "cluster-a.net-a", "instance_id": 1, "db_uid": 7}, id="site"),
    ],
)
def test_a_user_named_twice_is_refused(tree_type: type[BaseModel], tree: dict[str, JsonValue]) -> None:
    with pytest.raises(expected_exception=ValidationError):
        tree_type.model_validate(obj={**tree, "permissions": [USER, USER]})
