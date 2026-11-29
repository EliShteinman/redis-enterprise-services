from collections.abc import Callable
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget, SuccessfulClusterResponse
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    ClusterApiSettings,
    RoleApiSettings,
    UserApiSettings,
)
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials
from redis_enterprise_services.resources.cluster_object_body import without_fields
from redis_enterprise_services.resources.creation_body_builder import (
    role_creation_body_builder,
    spec_creation_body,
)
from redis_enterprise_services.resources.models import (
    ClusterObject,
    CreatedResource,
    DeletionStarted,
    NewRole,
    NewUser,
)
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

TARGET: ClusterTarget = ClusterTarget(
    network="local",
    api_url="https://cluster.local:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)
USER: NewUser = NewUser(name="app-user", password="p", role_uids=[5])
ANSWER: dict[str, JsonValue] = {"uid": 6, "name": "app-user", "role_uids": [5], "action_uid": "c7d4bccf"}


@pytest.fixture
def repository_answering() -> Callable[..., RestResourceRepository[NewUser]]:
    def answering(*, answer: JsonValue) -> RestResourceRepository[NewUser]:
        cluster_api_caller: MagicMock = create_autospec(spec=EdgeClusterApiCaller, instance=True)
        cluster_api_caller.send.return_value = SuccessfulClusterResponse(body=answer, cluster_state_id=None)
        return RestResourceRepository(
            cluster_api_caller=cluster_api_caller,
            cluster_api=ClusterApiSettings.load(),
            api=UserApiSettings.load(),
            build_body=spec_creation_body,
        )

    return answering


def test_start_creation_keeps_the_whole_answer(
    repository_answering: Callable[..., RestResourceRepository[NewUser]],
) -> None:
    created: CreatedResource = repository_answering(answer=ANSWER).start_creation(target=TARGET, spec=USER)

    assert created == CreatedResource(uid=6, name="app-user", action_uid="c7d4bccf", fields=ANSWER)


def test_an_unreadable_answer_names_the_fields_without_their_values(
    repository_answering: Callable[..., RestResourceRepository[NewUser]],
) -> None:
    repository: RestResourceRepository[NewUser] = repository_answering(
        answer={"name": "db1", "authentication_redis_pass": "s3cret"}
    )

    with pytest.raises(expected_exception=UnreadableClusterResponseError) as unreadable:
        repository.start_creation(target=TARGET, spec=USER)

    assert "s3cret" not in f"{unreadable.value.message} {unreadable.value.__cause__}"


def test_a_list_returns_every_object_in_full(
    repository_answering: Callable[..., RestResourceRepository[NewUser]],
) -> None:
    database: dict[str, JsonValue] = {"uid": 1, "name": "orders", "status": "active", "port": 12000}

    assert repository_answering(answer=[database]).list_objects(target=TARGET) == [
        ClusterObject(uid=1, name="orders", fields=database)
    ]


def test_a_deletion_keeps_only_its_action(
    repository_answering: Callable[..., RestResourceRepository[NewUser]],
) -> None:
    assert repository_answering(answer={"action_uid": "c7d4bccf"}).start_deletion(
        target=TARGET, uid=6
    ) == DeletionStarted(action_uid="c7d4bccf")


@pytest.mark.parametrize(argnames="name", argvalues=["no-such-user", "APP-USER"])
def test_only_objects_with_exactly_that_name_are_found(
    repository_answering: Callable[..., RestResourceRepository[NewUser]], name: str
) -> None:
    assert repository_answering(answer=[ANSWER]).find_by_name(target=TARGET, name=name) == []


def test_every_sent_field_but_the_unreturned_password_must_come_back_with_a_value(
    repository_answering: Callable[..., RestResourceRepository[NewUser]],
) -> None:
    created: CreatedResource = CreatedResource(
        uid=6, name="app-user", action_uid=None, fields={"name": "app-user", "role_uids": None}
    )

    assert repository_answering(answer=ANSWER).missing_fields(target=TARGET, spec=USER, created=created) == [
        "role_uids"
    ]


def test_secret_fields_are_dropped_and_the_rest_kept() -> None:
    fields: dict[str, JsonValue] = {"uid": 1, "authentication_admin_pass": "s", "port": 12000}

    assert without_fields(fields=fields, names=frozenset({"authentication_admin_pass"})) == {
        "uid": 1,
        "port": 12000,
    }


def test_the_role_creation_body_limits_the_role_to_its_databases_by_uid_strings() -> None:
    body: dict[str, JsonValue] = role_creation_body_builder(role=RoleApiSettings.load())(
        spec=NewRole(name="db1-app-role", management=RoleManagement.DB_VIEWER, database_uids=[1, 7]),
        cluster=ClusterAddress(network="net-a", api_url="https://c1:9443"),
    )

    assert body["resources"] == [{"type": "db", "uids": ["1", "7"]}]
