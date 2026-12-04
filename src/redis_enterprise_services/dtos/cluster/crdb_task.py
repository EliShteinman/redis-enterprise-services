from pydantic import BaseModel

from redis_enterprise_services.consts.errors import UNNAMED_CLUSTER_MESSAGE


class CrdbTaskError(BaseModel):
    cluster_name: str | None
    error_code: str | None

    def failing_site(self) -> str:
        return f"{self.cluster_name or UNNAMED_CLUSTER_MESSAGE}" + (
            "" if self.error_code is None else f" ({self.error_code})"
        )


class CrdbTask(BaseModel):
    status: str
    errors: list[CrdbTaskError]
