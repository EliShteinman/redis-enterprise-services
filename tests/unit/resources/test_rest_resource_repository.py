from collections.abc import Callable
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.consts.resource_apis import USER_API
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import (
    ActionStarted,
    CreatedResource,
)
from redis_enterprise_services.dtos.cluster.role_creation_body import RoleCreationBody
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase, StoredUser
from redis_enterprise_services.enums.cluster import ClusterResourceKind, RoleManagement
from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError
from redis_enterprise_services.resources.creation_body_builder import role_creation_body, spec_creation_body
from redis_enterprise_services.resources.models import NewRole, NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

USER: NewUser = NewUser(name="app-user", password="p", role_uids=[5])
ANSWER: dict[str, JsonValue] = {"uid": 6, "name": "app-user", "role_uids": [5], "action_uid": "c7d4bccf"}
STORED: StoredUser = StoredUser(uid=6, name="app-user", role_uids=[5])


@pytest.fixture
def repository_answering() -> Callable[..., RestResourceRepository[NewUser, StoredUser]]:
    def answering(*, answer: JsonValue) -> RestResourceRepository[NewUser, StoredUser]:
        connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
        connection.send.return_value = SuccessfulClusterResponse(body=answer, cluster_state_id=None)
        return RestResourceRepository(
            connection=connection,
            kind=ResourceKind(
                name=ClusterResourceKind.USER,
                api=USER_API,
                build_body=spec_creation_body,
                object_type=StoredUser,
            ),
        )

    return answering


def test_start_creation_keeps_the_stored_object(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]],
) -> None:
    created: CreatedResource = repository_answering(answer=ANSWER).start_creation(spec=USER)

    assert created == CreatedResource(uid=6, name="app-user", action_uid="c7d4bccf", fields=STORED)


def test_an_unreadable_answer_names_the_fields_without_their_values(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]],
) -> None:
    repository: RestResourceRepository[NewUser, StoredUser] = repository_answering(
        answer={"name": "db1", "authentication_redis_pass": "s3cret"}
    )

    with pytest.raises(expected_exception=UnreadableClusterResponseError) as unreadable:
        repository.start_creation(spec=USER)

    assert "s3cret" not in f"{unreadable.value.message} {unreadable.value.__cause__}"


def test_a_list_returns_every_stored_object(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]],
) -> None:
    assert repository_answering(answer=[ANSWER]).list_objects() == [STORED]


def test_a_deletion_keeps_only_its_action(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]],
) -> None:
    assert repository_answering(answer={"action_uid": "c7d4bccf"}).start_deletion(uid=6) == ActionStarted(
        action_uid="c7d4bccf"
    )


@pytest.mark.parametrize(argnames="name", argvalues=["no-such-user", "APP-USER"])
def test_only_objects_with_exactly_that_name_are_found(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]], name: str
) -> None:
    assert repository_answering(answer=[ANSWER]).find_by_name(name=name) == []


def test_every_sent_field_but_the_unreturned_password_must_come_back_with_a_value(
    repository_answering: Callable[..., RestResourceRepository[NewUser, StoredUser]],
) -> None:
    created: CreatedResource = CreatedResource(
        uid=6, name="app-user", action_uid=None, fields=StoredUser(uid=6, name="app-user")
    )

    assert repository_answering(answer=ANSWER).missing_fields(spec=USER, created=created) == ["role_uids"]


def test_the_role_creation_body_limits_the_role_to_its_databases_by_uid_strings() -> None:
    body: RoleCreationBody = role_creation_body(
        spec=NewRole(name="db1-app-role", management=RoleManagement.DB_VIEWER, database_uids=[1, 7])
    )

    assert body.model_dump(by_alias=True)["resources"] == [{"type": "db", "uids": ["1", "7"]}]


def test_a_stored_database_never_holds_the_password_the_cluster_returned() -> None:
    answer: dict[str, JsonValue] = {"uid": 1, "name": "orders", "authentication_redis_pass": "s3cret"}
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(body=answer, cluster_state_id=None)
    repository: RestResourceRepository[DatabaseToCreate, StoredDatabase] = RestResourceRepository(
        connection=connection, kind=ResourceKinds(default_tags=[]).database
    )

    assert "s3cret" not in repository.read(uid=1).model_dump_json()


@pytest.mark.parametrize(argnames="permissions", argvalues=[[{"role_uid": 4}], "oops"])
def test_a_permission_list_that_cannot_be_read_refuses_the_whole_read(permissions: JsonValue) -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(
        body={"uid": 7, "name": "orders", "roles_permissions": permissions}, cluster_state_id=None
    )

    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        RestResourceRepository(connection=connection, kind=ResourceKinds(default_tags=[]).database).read(
            uid=7
        )
