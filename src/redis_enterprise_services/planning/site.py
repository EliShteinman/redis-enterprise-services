from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.placement import address_of
from redis_enterprise_services.planning.spec.database_tree import SiteTree

SITE_KEY_SEPARATOR: str = "/"


class SiteKeys(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    prefix: str = ""

    def of(self, *, step_key: str) -> str:
        return f"{self.prefix}{step_key}"

    def owns(self, *, step_key: str) -> bool:
        return bool(self.prefix) and step_key.startswith(self.prefix)


SINGLE_SITE_KEYS: SiteKeys = SiteKeys()


class Site(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    keys: SiteKeys = SINGLE_SITE_KEYS

    @classmethod
    def alone(cls, *, cluster: ConfiguredCluster) -> Self:
        return cls(cluster=cluster)

    @classmethod
    def of_crdb(cls, *, cluster: ConfiguredCluster) -> Self:
        return cls(cluster=cluster, keys=SiteKeys(prefix=f"{cluster.fqdn}{SITE_KEY_SEPARATOR}"))

    @property
    def address(self) -> ClusterAddress:
        return address_of(cluster=self.cluster)


class PlacedSite(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: SiteTree


class Sites(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    members: list[Site] = Field(min_length=1)

    @classmethod
    def of_crdb(cls, *, clusters: list[ConfiguredCluster]) -> Self:
        return cls(members=[Site.of_crdb(cluster=cluster) for cluster in clusters])

    @property
    def coordinator(self) -> Site:
        return self.members[0]

    @property
    def clusters(self) -> list[ConfiguredCluster]:
        return [site.cluster for site in self.members]

    @property
    def addresses(self) -> list[ClusterAddress]:
        return [site.address for site in self.members]

    def placed(self, *, trees: list[SiteTree]) -> list[PlacedSite]:
        return [PlacedSite(site=site, tree=tree) for site, tree in zip(self.members, trees, strict=True)]

    def cluster_of_step(self, *, step_key: str) -> ConfiguredCluster:
        for site in self.members:
            if site.keys.owns(step_key=step_key):
                return site.cluster
        return self.coordinator.cluster
