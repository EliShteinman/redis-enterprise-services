from typing import Annotated

from pydantic import BeforeValidator, Field, JsonValue

from redis_enterprise_services.consts.crdbs import CRDB_TASK_COMPLETED_STATUS, CRDB_TASK_FAILED_STATUSES
from redis_enterprise_services.consts.errors import UNNAMED_CLUSTER_MESSAGE
from redis_enterprise_services.dtos.cluster.cluster_answer import ClusterAnswer, TextOrNone


class CrdbTaskError(ClusterAnswer):
    cluster_name: TextOrNone = None
    error_code: TextOrNone = None

    @property
    def failing_site(self) -> str:
        site: str = self.cluster_name if self.cluster_name else UNNAMED_CLUSTER_MESSAGE
        return f"{site} ({self.error_code})" if self.error_code else site

    def happened_on(self, *, cluster: str | None) -> bool:
        return self.cluster_name.lower() == cluster if self.cluster_name else False


def list_or_empty(value: JsonValue) -> list[JsonValue]:
    return value if isinstance(value, list) else []


class CrdbTask(ClusterAnswer):
    status: str
    errors: Annotated[list[CrdbTaskError], BeforeValidator(list_or_empty)] = Field(default_factory=list)
    crdb_guid: TextOrNone = None

    @property
    def is_completed(self) -> bool:
        return self.status == CRDB_TASK_COMPLETED_STATUS

    @property
    def is_failed(self) -> bool:
        return self.status in CRDB_TASK_FAILED_STATUSES

    @property
    def is_running(self) -> bool:
        return not self.is_completed and not self.is_failed
