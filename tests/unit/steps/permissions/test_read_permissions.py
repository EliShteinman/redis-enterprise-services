from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials
from redis_enterprise_services.resources.models import CreatedResource
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.steps.permissions.read_permissions import (
    PermissionsSnapshot,
    ReadPermission,
    ReadPermissionsInput,
    ReadPermissionsStep,
    WantedPermission,
)

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
RULE: str = "+@all ~orders:*"
STEP_INPUT: ReadPermissionsInput = ReadPermissionsInput(
    cluster=ADDRESS, wanted=[WantedPermission(user_uid=12, role_uid=4, acl_uid=9, acl_rule=RULE)]
)


def cluster_object(*, uid: int, name: str, fields: dict[str, JsonValue]) -> CreatedResource:
    return CreatedResource(uid=uid, name=name, action_uid=None, fields={"uid": uid, "name": name, **fields})


def repository(*, read: CreatedResource) -> MagicMock:
    mock: MagicMock = create_autospec(spec=RestResourceRepository, instance=True)
    mock.read_created.return_value = read
    return mock


def step_reading(*, user_role_uids: list[JsonValue] | None = None, rule: str = RULE) -> ReadPermissionsStep:
    return ReadPermissionsStep(
        reader=PermissionReader(
            users=repository(
                read=cluster_object(uid=12, name="app", fields={"role_uids": user_role_uids or [4]})
            ),
            roles=repository(read=cluster_object(uid=4, name="orders-app-role", fields={})),
            acls=repository(read=cluster_object(uid=9, name="orders-app-acl", fields={"acl": rule})),
            fields=ClusterApiSettings.load().fields,
        ),
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={
                ADDRESS.api_url: ClusterCredentials(username="admin", password=SecretStr("secret"))
            }
        ),
    )


def executed(*, step: ReadPermissionsStep) -> list[PermissionsSnapshot]:
    kept: list[PermissionsSnapshot] = []
    step.execute(step_input=STEP_INPUT, keep_result=lambda result: kept.append(result))
    return kept


def test_the_user_its_role_and_its_acl_are_read_for_every_wanted_permission() -> None:
    assert executed(step=step_reading()) == [
        PermissionsSnapshot(
            permissions=[
                ReadPermission(
                    user_uid=12,
                    user_name="app",
                    role_uid=4,
                    role_name="orders-app-role",
                    acl_uid=9,
                    acl_rule=RULE,
                )
            ]
        )
    ]


def test_an_acl_holding_another_rule_fails_the_read() -> None:
    with pytest.raises(expected_exception=IncompleteClusterObjectError):
        executed(step=step_reading(rule="+@read ~orders:*"))


def test_a_user_that_does_not_hold_its_role_fails_the_read() -> None:
    with pytest.raises(expected_exception=IncompleteClusterObjectError):
        executed(step=step_reading(user_role_uids=[5]))
