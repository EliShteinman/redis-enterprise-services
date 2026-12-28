from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class PreparedCrdbDeletion(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree

    @property
    def placed_sites(self) -> list[PlacedSite]:
        return self.sites.placed(trees=self.tree.sites)

    @property
    def coordinator(self) -> ConfiguredCluster:
        return self.sites.coordinator.cluster
