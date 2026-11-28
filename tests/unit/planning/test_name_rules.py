import re

import pytest

from redis_enterprise_services.config.redis_names_settings import NameLimit, RedisNamesSettings
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.config.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.exceptions.planning import InvalidNameError
from redis_enterprise_services.planning.name_rules import (
    ensure_valid_name,
    ensure_valid_user_names,
    name_violations,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec

LIMIT: NameLimit = NameLimit(pattern=re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$"), max_length=10)
NAMING: UserResourceNaming = UserResourceNaming(
    settings=UserResourcesSettings(
        acl_name_template="{database}-{user}-acl",
        role_name_template="{database}-{user}-role",
        role_management=RoleManagement.DB_VIEWER,
    )
)


@pytest.fixture
def redis_names(service_config: ServiceConfig) -> RedisNamesSettings:
    return service_config.redis_names


@pytest.mark.parametrize(
    argnames=("name", "violated"),
    argvalues=[
        pytest.param("orders-1", [], id="valid"),
        pytest.param("orders-123", [], id="exactly the max length"),
        pytest.param("orders_1", ["pattern"], id="outside the pattern"),
        pytest.param("orders-12345", ["max_length"], id="too long"),
        pytest.param("orders_12345", ["pattern", "max_length"], id="every broken rule is reported"),
    ],
)
def test_each_broken_rule_is_reported(name: str, violated: list[str]) -> None:
    assert [violation.split(":")[0] for violation in name_violations(name=name, limit=LIMIT)] == violated


def test_an_invalid_name_is_refused() -> None:
    with pytest.raises(expected_exception=InvalidNameError):
        ensure_valid_name(name="orders_1", limit=LIMIT)


def spec_with_user(*, name: str) -> DatabaseSpec:
    return DatabaseSpec(
        database=NewDatabase(name="orders", memory_size=1),
        users=[DatabaseUserSpec(name=name, password="p-passw0rd", acl_rule="+@all")],
    )


@pytest.mark.parametrize(argnames="name", argvalues=["app", "app_1", "a.b", "a@b", "a b"])
def test_names_redis_accepts_for_the_user_its_acl_and_role_pass(
    name: str, redis_names: RedisNamesSettings
) -> None:
    ensure_valid_user_names(spec=spec_with_user(name=name), naming=NAMING, redis_names=redis_names)


@pytest.mark.parametrize(
    argnames="name",
    argvalues=[
        pytest.param('a"b', id="refused by Redis for a user"),
        pytest.param("a/b", id="fine for a user, refused by Redis in the ACL and role names"),
        pytest.param("שם", id="not ASCII"),
        pytest.param("a" * 250, id="derived names longer than 255"),
    ],
)
def test_names_redis_refuses_are_refused_at_once(name: str, redis_names: RedisNamesSettings) -> None:
    with pytest.raises(expected_exception=InvalidNameError):
        ensure_valid_user_names(spec=spec_with_user(name=name), naming=NAMING, redis_names=redis_names)
