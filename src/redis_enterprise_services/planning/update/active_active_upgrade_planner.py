import logging
from functools import partial

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.upgraded_version import UpgradedVersion
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    UPGRADE_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.placed_crdb import (
    PlacedCrdb,
    read_permissions_on_every_site,
)
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.upgrade_crdb import UpgradeCrdbInput
from redis_enterprise_services.steps.read_database import ReadDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbUpgrade(PlacedCrdb):
    version: str


class ActiveActiveUpgradePlanner:
    def __init__(
        self,
        *,
        upgrade_crdb: SagaStep[UpgradeCrdbInput, UpgradedVersion],
        read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        read_crdb_after_pivot: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._upgrade_crdb: SagaStep[UpgradeCrdbInput, UpgradedVersion] = upgrade_crdb
        self._read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = (
            read_database_after_pivot
        )
        self._read_crdb_after_pivot: SagaStep[ReadCrdbInput, CrdbConfigSnapshot] = read_crdb_after_pivot
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, saga_id: str, upgrade: CrdbUpgrade) -> SagaPlan:
        steps: list[AnyPlannedStep] = [
            *read_permissions_on_every_site(crdb=upgrade, permissions_steps=self._permissions_steps),
            self._upgrade_step(saga_id=saga_id, upgrade=upgrade),
            *self._read_database_steps(upgrade=upgrade),
            self._read_crdb_step(upgrade=upgrade),
        ]
        logger.info(
            msg=f"upgrading Active-Active {upgrade.tree.name} to Redis {upgrade.version} plans "
            f"{len(steps)} steps"
        )
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=upgrade.sites.clusters, database_name=upgrade.tree.name, user_names=[]
            ),
        )

    def planned_changes(self, *, upgrade: CrdbUpgrade) -> list[PlannedResource]:
        return [
            PlannedResource(
                step_key=UPGRADE_STEP_KEY,
                cluster_url=upgrade.sites.coordinator.cluster.api_url,
                resource_type=ClusterResourceKind.CRDB,
                name=upgrade.tree.name,
                crdb_guid=upgrade.tree.crdb_guid,
            )
        ]

    def _upgrade_step(self, *, saga_id: str, upgrade: CrdbUpgrade) -> AnyPlannedStep:
        step_input: UpgradeCrdbInput = UpgradeCrdbInput(
            guid=upgrade.guid,
            databases=upgrade.databases,
            version=upgrade.version,
            task_id=crdb_task_id(saga_id=saga_id, step_key=UPGRADE_STEP_KEY),
        )
        return PlannedStep(
            key=UPGRADE_STEP_KEY,
            step=self._upgrade_crdb,
            build_input=partial(fixed_input, step_input=step_input),
        )

    def _read_database_steps(self, *, upgrade: CrdbUpgrade) -> list[AnyPlannedStep]:
        return [
            PlannedStep(
                key=placed.site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                step=self._read_database_after_pivot,
                build_input=partial(
                    fixed_input,
                    step_input=ReadDatabaseInput(
                        cluster=placed.site.address,
                        uid=placed.tree.db_uid,
                        expected_values=DatabaseFields(),
                    ),
                ),
            )
            for placed in upgrade.placed_sites
        ]

    def _read_crdb_step(self, *, upgrade: CrdbUpgrade) -> AnyPlannedStep:
        step_input: ReadCrdbInput = ReadCrdbInput(
            coordinator=upgrade.sites.coordinator.address,
            guid=upgrade.guid,
        )
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self._read_crdb_after_pivot,
            build_input=partial(fixed_input, step_input=step_input),
        )
