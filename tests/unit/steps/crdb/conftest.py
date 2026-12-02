from collections.abc import Callable
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

type CrdbTasksOver = Callable[[MagicMock], CrdbTasks]


class ScriptedCrdbTasks(CrdbTasks):
    def __init__(self, *, task_reads: MagicMock) -> None:
        super().__init__(
            status_polling=create_autospec(spec=StatusPolling, instance=True), settings=CrdbTaskSettings()
        )
        self._task_reads: MagicMock = task_reads

    def read_task(self, *, connection: ClusterConnection, task_id: str) -> JsonValue:
        return self._task_reads.read_task(connection=connection, task_id=task_id)

    def wait_until_finished(self, *, connection: ClusterConnection, task_id: str) -> JsonValue:
        return self._task_reads.wait_until_finished(connection=connection, task_id=task_id)


def crdbs_returning(repository: MagicMock) -> MagicMock:
    crdbs: MagicMock = create_autospec(spec=CrdbRepositories, instance=True)
    crdbs.on.return_value = repository
    return crdbs


def opened_clusters() -> MagicMock:
    clusters: MagicMock = create_autospec(spec=ClusterResourcesOpener, instance=True)
    clusters.open.return_value.connection = create_autospec(spec=ClusterConnection, instance=True)
    return clusters


@pytest.fixture
def crdb_tasks_over() -> CrdbTasksOver:
    return lambda task_reads: ScriptedCrdbTasks(task_reads=task_reads)
