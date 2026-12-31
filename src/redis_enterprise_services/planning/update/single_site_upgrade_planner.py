import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    UPGRADE_STEP_KEY,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_settings_planner import held_permission
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.upgrade_database import UpgradeDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)


class DatabaseUpgrade(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: DatabaseTree
    version: str


class SingleSiteUpgradePlanner:
    def __init__(
        self,
        *,
        upgrade_database: SagaStep[UpgradeDatabaseInput, UpgradedVersion],
        read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._upgrade_database: SagaStep[UpgradeDatabaseInput, UpgradedVersion] = upgrade_database
        self._read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = (
            read_database_after_pivot
        )
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, upgrade: DatabaseUpgrade) -> SagaPlan:
        logger.info(
            msg=f"upgrading {upgrade.tree.name} on {upgrade.site.cluster.fqdn} to Redis "
            f"{upgrade.version} is planned"
        )
        return SagaPlan(
            steps=[
                self._read_permissions_step(upgrade=upgrade),
                self._upgrade_step(upgrade=upgrade),
                self._read_database_step(upgrade=upgrade),
            ],
            lock_keys=lock_keys(
                clusters=[upgrade.site.cluster], database_name=upgrade.tree.name, user_names=[]
            ),
        )

    def planned_changes(self, *, upgrade: DatabaseUpgrade) -> list[PlannedResource]:
        return [
            PlannedResource(
                step_key=UPGRADE_STEP_KEY,
                cluster_url=upgrade.site.cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=upgrade.tree.name,
                uid=upgrade.tree.db_uid,
            )
        ]

    def _read_permissions_step(self, *, upgrade: DatabaseUpgrade) -> AnyPlannedStep:
        return self._permissions_steps.read_permissions_step(
            key=READ_PERMISSIONS_STEP_KEY,
            address=upgrade.site.address,
            sources=[held_permission(user=user) for user in upgrade.tree.permissions],
        )

    def _upgrade_step(self, *, upgrade: DatabaseUpgrade) -> AnyPlannedStep:
        step_input: UpgradeDatabaseInput = UpgradeDatabaseInput(
            cluster=upgrade.site.address, uid=upgrade.tree.db_uid, version=upgrade.version
        )
        return PlannedStep(
            key=UPGRADE_STEP_KEY,
            step=self._upgrade_database,
            build_input=partial(fixed_input, step_input=step_input),
        )

    def _read_database_step(self, *, upgrade: DatabaseUpgrade) -> AnyPlannedStep:
        step_input: ReadDatabaseInput = ReadDatabaseInput(
            cluster=upgrade.site.address, uid=upgrade.tree.db_uid, expected_values=DatabaseFields()
        )
        return PlannedStep(
            key=READ_DATABASE_STEP_KEY,
            step=self._read_database_after_pivot,
            build_input=partial(fixed_input, step_input=step_input),
        )
