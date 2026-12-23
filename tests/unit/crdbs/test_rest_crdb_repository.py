from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.cluster import (
    CrdbTaskIdMismatchError,
    UnreadableClusterResponseError,
)


def repository_answering(*, body: JsonValue) -> RestCrdbRepository:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.api_url = "https://cluster-a:9443"
    connection.send.return_value = SuccessfulClusterResponse(body=body, cluster_state_id=None)
    return RestCrdbRepository(
        connection=connection,
        connections=create_autospec(spec=ClusterConnections, instance=True),
        database_body_builder=DatabaseCreationBodyBuilder(default_tags=[]),
        task_settings=CrdbTaskSettings(),
    )


@pytest.mark.parametrize(argnames="body", argvalues=[[], {"other": []}, {"crdbs": [{"name": 1}]}])
def test_a_crdb_list_that_cannot_be_read_is_an_unreadable_answer(body: JsonValue) -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        repository_answering(body=body).list_crdb_names()


def test_the_crdb_names_are_read_even_when_a_crdb_has_an_unexpected_shape() -> None:
    names: set[str] = repository_answering(
        body={"crdbs": [{"name": "orders", "instances": "odd"}]}
    ).list_crdb_names()

    assert names == {"orders"}


def test_a_crdb_whose_instance_url_is_not_a_cluster_address_is_an_unreadable_answer() -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        repository_answering(
            body={
                "guid": "g",
                "name": "orders",
                "default_db_config": {},
                "instances": [{"id": 1, "cluster": {"url": "cluster-a:9443"}}],
            }
        ).read(guid="g")


def test_a_task_started_under_another_id_is_a_task_id_mismatch() -> None:
    with pytest.raises(expected_exception=CrdbTaskIdMismatchError):
        repository_answering(body={"id": "another", "status": "queued"}).start_deletion(
            guid="g", task_id="ours"
        )


def test_a_task_started_under_our_id_in_upper_case_is_accepted() -> None:
    repository_answering(
        body={"id": "16A0C036-6D3A-4AD0-9352-A56108EA8138", "status": "queued"}
    ).start_deletion(guid="g", task_id="16a0c036-6d3a-4ad0-9352-a56108ea8138")


def test_an_instance_update_sends_only_the_fields_that_change() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(body={"id": "t"}, cluster_state_id=None)
    repository: RestCrdbRepository = RestCrdbRepository(
        connection=connection,
        connections=create_autospec(spec=ClusterConnections, instance=True),
        database_body_builder=DatabaseCreationBodyBuilder(default_tags=[]),
        task_settings=CrdbTaskSettings(),
    )

    repository.start_instances_update(
        guid="g", values_by_instance={2: DatabaseFields(roles_permissions=[])}, task_id="t"
    )

    assert connection.send.call_args.kwargs["call"].body == {
        "instances": [{"id": 2, "db_config": {"roles_permissions": []}}]
    }


def test_a_creation_sends_the_database_as_a_single_site_creation_does() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(body={"id": "t"}, cluster_state_id=None)
    builder: DatabaseCreationBodyBuilder = DatabaseCreationBodyBuilder(default_tags=[])
    database: DatabaseToCreate = DatabaseToCreate(
        name="orders", memory_size=100, default_user_password="s3cret"
    )

    RestCrdbRepository(
        connection=connection,
        connections=create_autospec(spec=ClusterConnections, instance=True),
        database_body_builder=builder,
        task_settings=CrdbTaskSettings(),
    ).start_creation(members=[], database=database, settings=CrdbCreationSettings(), task_id="t")

    assert connection.send.call_args.kwargs["call"].body["default_db_config"] == {
        "name": "orders",
        "memory_size": 100,
        "default_user": True,
        "tags": [],
        "authentication_redis_pass": "s3cret",
    }


def repository_over(*, connection: MagicMock) -> RestCrdbRepository:
    connection.send.return_value = SuccessfulClusterResponse(body={"id": "t"}, cluster_state_id=None)
    return RestCrdbRepository(
        connection=connection,
        connections=create_autospec(spec=ClusterConnections, instance=True),
        database_body_builder=DatabaseCreationBodyBuilder(default_tags=[]),
        task_settings=CrdbTaskSettings(),
    )


def sent_by(*, connection: MagicMock) -> tuple[str, str, JsonValue]:
    call: ClusterCall = connection.send.call_args.kwargs["call"]
    return call.method, call.path, call.body


def test_a_regular_removal_does_not_mention_force() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)

    repository_over(connection=connection).start_instance_removal(guid="g", instance_id=2, task_id="t")

    assert "force_remove" not in str(sent_by(connection=connection))


def test_a_forced_removal_asks_the_cluster_to_force_it() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)

    repository_over(connection=connection).start_forced_instance_removal(guid="g", instance_id=2, task_id="t")

    assert sent_by(connection=connection) == (
        "POST",
        "/v1/crdbs/g/updates",
        {"remove_instances": {"instances": [2], "force_remove": True}},
    )


def test_a_purge_names_the_instance_to_clean() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)

    repository_over(connection=connection).start_purge(guid="g", instance_id=2, task_id="t")

    assert sent_by(connection=connection) == ("PUT", "/v1/crdbs/g/purge", {"instances": [2]})
