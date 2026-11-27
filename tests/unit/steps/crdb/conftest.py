from collections.abc import Callable
from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue

from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.config.redis_api_settings import CrdbTaskSettings, WaitSettings

TASK_SETTINGS: CrdbTaskSettings = CrdbTaskSettings(
    result_ttl=timedelta(days=1),
    wait=WaitSettings(poll_interval=timedelta(seconds=2), timeout=timedelta(seconds=600)),
)

type CrdbTasksOver = Callable[[MagicMock], CrdbTasks]


class ScriptedCrdbTasks(CrdbTasks):
    def __init__(self, *, task_reads: MagicMock) -> None:
        super().__init__(
            cluster_api_caller=create_autospec(spec=EdgeClusterApiCaller, instance=True),
            status_polling=create_autospec(spec=StatusPolling, instance=True),
            settings=TASK_SETTINGS,
        )
        self._task_reads: MagicMock = task_reads

    def read_task(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        return self._task_reads.read_task(target=target, task_id=task_id)

    def wait_until_finished(self, *, target: ClusterTarget, task_id: str) -> JsonValue:
        return self._task_reads.wait_until_finished(target=target, task_id=task_id)


@pytest.fixture
def crdb_tasks_over() -> CrdbTasksOver:
    return lambda task_reads: ScriptedCrdbTasks(task_reads=task_reads)
