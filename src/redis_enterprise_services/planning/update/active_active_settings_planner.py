import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    IRREVERSIBLE_SETTINGS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    SETTINGS_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_settings_planner import held_permission
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.grow_crdb_shards import GrowCrdbShardsInput, GrownShards
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_settings import UpdateCrdbSettingsInput
from redis_enterprise_services.steps.read_database import ReadDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbSettingsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree
    settings: CrdbSettings

    @property
    def guid(self) -> str:
        return str(self.tree.crdb_guid)

    @property
    def placed_sites(self) -> list[PlacedSite]:
        return self.sites.placed(trees=self.tree.sites)

    @property
    def databases(self) -> list[LocalDatabase]:
        return [LocalDatabase(cluster=site.address, db_uid=tree.db_uid) for site, tree in self.placed_sites]

    @property
    def reversible_settings(self) -> CrdbSettings:
        return self.settings.model_copy(
            update={"database": self.settings.database.without(names=["shards_count"])}
        )

    @property
    def new_shards_count(self) -> int | None:
        return self.settings.database.shards_count

    @property
    def expected_config(self) -> CrdbDatabaseConfig:
        return CrdbDatabaseConfig.model_validate(obj=self.settings.database.model_dump())


class ActiveActiveSettingsPlanner:
    def __init__(
        self,
        *,
        update_settings: SagaStep[UpdateCrdbSettingsInput, CrdbSettings],
        grow_shards: SagaStep[GrowCrdbShardsInput, GrownShards],
        read_database: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        read_crdb_after_pivot: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._update_settings: SagaStep[UpdateCrdbSettingsInput, CrdbSettings] = update_settings
        self._grow_shards: SagaStep[GrowCrdbShardsInput, GrownShards] = grow_shards
        self._read_database: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = read_database
        self._read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = (
            read_database_after_pivot
        )
        self._read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot] = read_crdb
        self._read_crdb_after_pivot: SagaStep[ReadCrdbInput, CrdbConfigSnapshot] = read_crdb_after_pivot
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, saga_id: str, update: CrdbSettingsUpdate) -> SagaPlan:
        steps: list[AnyPlannedStep] = [
            *self._settings_steps(saga_id=saga_id, update=update),
            *self._read_permissions_steps(update=update),
            *self._shards_steps(saga_id=saga_id, update=update),
            *self._read_database_steps(update=update),
            self._read_crdb_step(update=update),
        ]
        logger.info(msg=f"updating the settings of Active-Active {update.tree.name} plans {len(steps)} steps")
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=update.sites.clusters, database_name=update.tree.name, user_names=[]
            ),
        )

    def planned_changes(self, *, update: CrdbSettingsUpdate) -> list[PlannedResource]:
        return [
            PlannedResource(
                step_key=step_key,
                cluster_url=update.sites.coordinator.cluster.api_url,
                resource_type=ClusterResourceKind.CRDB,
                name=update.tree.name,
                crdb_guid=update.tree.crdb_guid,
            )
            for step_key in changing_step_keys(update=update)
        ]

    def _settings_steps(self, *, saga_id: str, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        if update.reversible_settings.is_empty:
            return []
        step_input: UpdateCrdbSettingsInput = UpdateCrdbSettingsInput(
            guid=update.guid,
            databases=update.databases,
            instance_ids=[site.instance_id for site in update.tree.sites],
            settings=update.reversible_settings,
            task_id=crdb_task_id(saga_id=saga_id, step_key=SETTINGS_STEP_KEY),
        )
        return [
            PlannedStep(
                key=SETTINGS_STEP_KEY,
                step=self._update_settings,
                build_input=partial(fixed_input, step_input=step_input),
            )
        ]

    def _shards_steps(self, *, saga_id: str, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        if not update.new_shards_count:
            return []
        step_input: GrowCrdbShardsInput = GrowCrdbShardsInput(
            guid=update.guid,
            databases=update.databases,
            shards_count=update.new_shards_count,
            task_id=crdb_task_id(saga_id=saga_id, step_key=IRREVERSIBLE_SETTINGS_STEP_KEY),
        )
        return [
            PlannedStep(
                key=IRREVERSIBLE_SETTINGS_STEP_KEY,
                step=self._grow_shards,
                build_input=partial(fixed_input, step_input=step_input),
            )
        ]

    def _read_permissions_steps(self, *, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        return [
            self._permissions_steps.read_permissions_step(
                key=site.keys.of(step_key=READ_PERMISSIONS_STEP_KEY),
                address=site.address,
                sources=[held_permission(user=user) for user in tree.permissions],
            )
            for site, tree in update.placed_sites
        ]

    def _read_database_steps(self, *, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        return [
            PlannedStep(
                key=site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                step=self._read_database_after_pivot if update.new_shards_count else self._read_database,
                build_input=partial(
                    fixed_input,
                    step_input=ReadDatabaseInput(
                        cluster=site.address,
                        uid=tree.db_uid,
                        expected_values=update.settings.database,
                    ),
                ),
            )
            for site, tree in update.placed_sites
        ]

    def _read_crdb_step(self, *, update: CrdbSettingsUpdate) -> AnyPlannedStep:
        step_input: ReadCrdbInput = ReadCrdbInput(
            coordinator=update.sites.coordinator.address,
            guid=update.guid,
            expected_config=update.expected_config,
            expected_settings=update.settings.crdb,
        )
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self._read_crdb_after_pivot if update.new_shards_count else self._read_crdb,
            build_input=partial(fixed_input, step_input=step_input),
        )


def changing_step_keys(*, update: CrdbSettingsUpdate) -> list[str]:
    settings_keys: list[str] = [] if update.reversible_settings.is_empty else [SETTINGS_STEP_KEY]
    shards_keys: list[str] = [IRREVERSIBLE_SETTINGS_STEP_KEY] if update.new_shards_count else []
    return [*settings_keys, *shards_keys]
