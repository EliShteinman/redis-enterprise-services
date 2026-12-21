from pydantic import BaseModel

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
