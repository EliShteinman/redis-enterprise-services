from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of


class SiteKeys(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    prefix: str = ""

    def of(self, *, step_key: str) -> str:
        return f"{self.prefix}{step_key}"


SINGLE_SITE_KEYS: SiteKeys = SiteKeys()


class Site(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    keys: SiteKeys = SINGLE_SITE_KEYS

    @classmethod
    def alone(cls, *, cluster: ConfiguredCluster) -> Self:
        return cls(cluster=cluster)

    @property
    def address(self) -> ClusterAddress:
        return address_of(cluster=self.cluster)
