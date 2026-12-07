from pydantic import BaseModel

from redis_enterprise_services.consts.crdbs import CRDB_TASK_COMPLETED_STATUS, CRDB_TASK_FAILED_STATUSES
from redis_enterprise_services.consts.errors import UNNAMED_CLUSTER_MESSAGE


class CrdbTaskError(BaseModel):
    cluster_name: str | None
    error_code: str | None

    def failing_site(self) -> str:
        return f"{self.cluster_name or UNNAMED_CLUSTER_MESSAGE}" + (
            f" ({self.error_code})" if self.error_code is not None else ""
        )


class CrdbTask(BaseModel):
    status: str
    errors: list[CrdbTaskError]
    crdb_guid: str | None

    def is_finished(self) -> bool:
        return self.status == CRDB_TASK_COMPLETED_STATUS

    def is_running(self) -> bool:
        return not self.is_finished() and self.status not in CRDB_TASK_FAILED_STATUSES
