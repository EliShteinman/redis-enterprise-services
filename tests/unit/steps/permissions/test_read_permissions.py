from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.steps.permissions_snapshot import PermissionsSnapshot, ReadPermission
from redis_enterprise_services.exceptions.cluster import ValuesNotHeldError
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.steps.permissions.read_permissions import (
    ReadPermissionsInput,
    ReadPermissionsStep,
)

ADDRESS: ClusterAddress = ClusterAddress(network="local", api_url="https://cluster.local:9443")
RULE: str = "+@all ~orders:*"
STEP_INPUT: ReadPermissionsInput = ReadPermissionsInput(
    cluster=ADDRESS, wanted=[WantedPermission(user_uid=12, role_uid=4, acl_uid=9, acl_rule=RULE)]
)


def answer(*, uid: int, name: str, fields: dict[str, JsonValue]) -> MagicMock:
    response: MagicMock = MagicMock()
    response.body = {"uid": uid, "name": name, **fields}
    return response


def step_reading(*, user_role_uids: list[JsonValue] | None = None, rule: str = RULE) -> ReadPermissionsStep:
    answers: dict[str, MagicMock] = {
        "/v1/users/12": answer(uid=12, name="app", fields={"role_uids": user_role_uids or [4]}),
        "/v1/roles/4": answer(uid=4, name="orders-app-role", fields={}),
        "/v1/redis_acls/9": answer(uid=9, name="orders-app-acl", fields={"acl": rule}),
    }
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)

    def send(*, call: ClusterCall) -> MagicMock:
        return answers[call.path]

    connection.send.side_effect = send
    connections: MagicMock = create_autospec(spec=ClusterConnections, instance=True)
    connections.open.return_value = connection
    kinds: ResourceKinds = ResourceKinds(default_tags=[])
    return ReadPermissionsStep(
        reader=PermissionReader(
            users=ResourceRepositoryOpener(connections=connections, kind=kinds.user),
            roles=ResourceRepositoryOpener(connections=connections, kind=kinds.role),
            acls=ResourceRepositoryOpener(connections=connections, kind=kinds.acl),
        )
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
    with pytest.raises(expected_exception=ValuesNotHeldError):
        executed(step=step_reading(rule="+@read ~orders:*"))


def test_a_user_that_does_not_hold_its_role_fails_the_read() -> None:
    with pytest.raises(expected_exception=ValuesNotHeldError):
        executed(step=step_reading(user_role_uids=[5]))
