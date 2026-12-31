from redis_enterprise_services.planning.spec.database_tree import UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions.users_diff import UsersDiff, users_diff

APP: UserTree = UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)
OLD: UserTree = UserTree(user_uid=13, user_name="old", role_uid=5, role_name="orders-old-role", acl_uid=10)
DIFF: UsersDiff = users_diff(
    held=[APP, OLD],
    desired=[
        DesiredUser(name="new", acl_rule="+@read ~orders:*", password="N3w-Passw0rd"),
        DesiredUser(name="app", acl_rule="+@all ~orders:*"),
    ],
)


def test_a_desired_user_the_tree_does_not_hold_is_added() -> None:
    assert [user.name for user in DIFF.added] == ["new"]


def test_a_desired_user_the_tree_holds_is_kept() -> None:
    assert [user.held for user in DIFF.kept] == [APP]


def test_a_tree_user_that_is_not_desired_is_removed() -> None:
    assert DIFF.removed == [OLD]


def test_only_a_kept_user_sent_with_a_password_gets_a_new_one() -> None:
    kept_with_password: UsersDiff = users_diff(
        held=[APP, OLD],
        desired=[
            DesiredUser(name="app", acl_rule="+@all ~orders:*", password="N3w-Passw0rd"),
            DesiredUser(name="old", acl_rule="+@all ~orders:*"),
        ],
    )

    assert [new.held.user_name for new in kept_with_password.new_passwords] == ["app"]
