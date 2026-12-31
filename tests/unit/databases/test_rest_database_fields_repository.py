from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import SuccessfulClusterResponse
from redis_enterprise_services.databases.rest_database_fields_repository import (
    RestDatabaseFieldsRepository,
    fields_snapshot,
)
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.cluster import UnreadableClusterResponseError


def test_an_answer_without_a_cluster_state_id_is_unreadable() -> None:
    with pytest.raises(expected_exception=UnreadableClusterResponseError):
        fields_snapshot(
            response=SuccessfulClusterResponse(body={"status": "active"}, cluster_state_id=None), uid=1
        )


def test_reading_fields_keeps_only_those_fields_from_the_whole_database() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(
        body={"memory_size": 100, "eviction_policy": "volatile-lru", "port": 12000, "name": "orders"},
        cluster_state_id=7,
    )

    assert RestDatabaseFieldsRepository(connection=connection).read_fields(
        uid=1, field_names=["memory_size", "eviction_policy"]
    ) == DatabaseFieldsSnapshot(
        values=DatabaseFields(memory_size=100, eviction_policy="volatile-lru"), cluster_state_id=7
    )


def test_an_update_sends_only_the_fields_that_change() -> None:
    connection: MagicMock = create_autospec(spec=ClusterConnection, instance=True)
    connection.send.return_value = SuccessfulClusterResponse(body={"uid": 1}, cluster_state_id=8)

    RestDatabaseFieldsRepository(connection=connection).update_fields_if_state_unchanged(
        uid=1, values=DatabaseFields(memory_size=200, slave_ha=False), cluster_state_id=7
    )

    assert connection.send.call_args.kwargs["call"].body == {"memory_size": 200, "slave_ha": False}
