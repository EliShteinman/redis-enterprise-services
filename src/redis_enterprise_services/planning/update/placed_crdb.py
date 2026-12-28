from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.keys import READ_PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_settings_planner import held_permission
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase


class PlacedCrdb(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree

    @property
    def guid(self) -> str:
        return str(self.tree.crdb_guid)

    @property
    def placed_sites(self) -> list[PlacedSite]:
        return self.sites.placed(trees=self.tree.sites)

    @property
    def databases(self) -> list[LocalDatabase]:
        return [
            LocalDatabase(cluster=placed.site.address, db_uid=placed.tree.db_uid)
            for placed in self.placed_sites
        ]


def read_permissions_on_every_site(
    *, crdb: PlacedCrdb, permissions_steps: PermissionsSteps
) -> list[AnyPlannedStep]:
    return [
        permissions_steps.read_permissions_step(
            key=placed.site.keys.of(step_key=READ_PERMISSIONS_STEP_KEY),
            address=placed.site.address,
            sources=[held_permission(user=user) for user in placed.tree.permissions],
        )
        for placed in crdb.placed_sites
    ]
