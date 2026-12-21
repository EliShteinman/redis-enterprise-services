from pydantic import BaseModel

from redis_enterprise_services.consts.crdbs import CRDB_TASK_COMPLETED_STATUS, CRDB_TASK_FAILED_STATUSES
from redis_enterprise_services.consts.errors import UNNAMED_CLUSTER_MESSAGE


class CrdbTaskError(BaseModel):
    cluster_name: str | None
    error_code: str | None

    @property
    def failing_site(self) -> str:
        site: str = self.cluster_name if self.cluster_name else UNNAMED_CLUSTER_MESSAGE
        return f"{site} ({self.error_code})" if self.error_code else site

    def happened_on(self, *, cluster: str | None) -> bool:
        return self.cluster_name.lower() == cluster if self.cluster_name else False


class CrdbTask(BaseModel):
    status: str
    errors: list[CrdbTaskError]
    crdb_guid: str | None

    @property
    def is_finished(self) -> bool:
        return self.status == CRDB_TASK_COMPLETED_STATUS

    @property
    def is_running(self) -> bool:
        return not self.is_finished and self.status not in CRDB_TASK_FAILED_STATUSES
