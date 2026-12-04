from collections.abc import Callable
from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster.waiting.watched_crdb_task import crdb_task_of
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.dtos.cluster.crdb_task import CrdbTask

type CrdbTasksOver = Callable[[MagicMock], CrdbTasks]


class ScriptedCrdbTasks(CrdbTasks):
    def __init__(self, *, task_reads: MagicMock) -> None:
        super().__init__(
            status_polling=create_autospec(spec=StatusPolling, instance=True),
            settings=CrdbTaskSettings(),
            connections=create_autospec(spec=ClusterConnections, instance=True),
        )
        self._task_reads: MagicMock = task_reads

    def read_task(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask:
        return crdb_task_of(
            body=self._task_reads.read_task(cluster=cluster, task_id=task_id), subject=task_id
        )

    def wait_until_finished(self, *, cluster: ClusterAddress, task_id: str) -> CrdbTask:
        return crdb_task_of(
            body=self._task_reads.wait_until_finished(cluster=cluster, task_id=task_id), subject=task_id
        )


def crdbs_returning(repository: MagicMock) -> MagicMock:
    crdbs: MagicMock = create_autospec(spec=CrdbRepositoryOpener, instance=True)
    crdbs.open.return_value = repository
    return crdbs


@pytest.fixture
def crdb_tasks_over() -> CrdbTasksOver:
    return lambda task_reads: ScriptedCrdbTasks(task_reads=task_reads)
