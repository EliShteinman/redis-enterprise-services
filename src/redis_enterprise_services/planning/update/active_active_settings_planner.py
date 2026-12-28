import logging
from functools import partial

from redis_enterprise_services.consts.databases import IRREVERSIBLE_DATABASE_FIELDS
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.grown_shards import GrownShards
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    IRREVERSIBLE_SETTINGS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    SETTINGS_STEP_KEY,
    SITE_VALUES_STEP_KEY,
    crdb_task_id,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.placed_crdb import (
    PlacedCrdb,
    read_permissions_on_every_site,
)
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.grow_crdb_shards import GrowCrdbShardsInput
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_settings import UpdateCrdbSettingsInput
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)


class CrdbSettingsUpdate(PlacedCrdb):
    settings: CrdbSettings
    values_set_on_every_site: DatabaseFields = DatabaseFields()

    @property
    def reversible_settings(self) -> CrdbSettings:
        return self.settings.model_copy(
            update={"database": self.settings.database.without(names=sorted(IRREVERSIBLE_DATABASE_FIELDS))}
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
        set_default_user_password: SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot],
        grow_shards: SagaStep[GrowCrdbShardsInput, GrownShards],
        read_database: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        read_crdb_after_pivot: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._update_settings: SagaStep[UpdateCrdbSettingsInput, CrdbSettings] = update_settings
        self._set_default_user_password: SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot] = (
            set_default_user_password
        )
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
            *self._site_values_steps(update=update),
            *self._settings_steps(saga_id=saga_id, update=update),
            *read_permissions_on_every_site(crdb=update, permissions_steps=self._permissions_steps),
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
        return crdb_changes(update=update) + database_changes_on_every_site(update=update)

    def _settings_steps(self, *, saga_id: str, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        if update.reversible_settings.is_empty:
            return []
        step_input: UpdateCrdbSettingsInput = UpdateCrdbSettingsInput(
            guid=update.guid,
            databases=update.databases,
            instance_ids=[site.instance_id for site in update.tree.sites],
            settings=update.reversible_settings,
            task_id=crdb_task_id(saga_id=saga_id, step_key=SETTINGS_STEP_KEY),
            sites_are_restored_separately=bool(update.values_set_on_every_site.filled_field_names()),
        )
        return [
            PlannedStep(
                key=SETTINGS_STEP_KEY,
                step=self._update_settings,
                build_input=partial(fixed_input, step_input=step_input),
            )
        ]

    def _site_values_steps(self, *, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        if not update.values_set_on_every_site.filled_field_names():
            return []
        return [
            PlannedStep(
                key=placed.site.keys.of(step_key=SITE_VALUES_STEP_KEY),
                step=self._set_default_user_password,
                build_input=partial(
                    fixed_input,
                    step_input=UpdateDatabaseInput(
                        cluster=placed.site.address,
                        uid=placed.tree.db_uid,
                        values=update.values_set_on_every_site,
                    ),
                ),
            )
            for placed in update.placed_sites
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

    def _read_database_steps(self, *, update: CrdbSettingsUpdate) -> list[AnyPlannedStep]:
        return [
            PlannedStep(
                key=placed.site.keys.of(step_key=READ_DATABASE_STEP_KEY),
                step=self._read_database_after_pivot if update.new_shards_count else self._read_database,
                build_input=partial(
                    fixed_input,
                    step_input=ReadDatabaseInput(
                        cluster=placed.site.address,
                        uid=placed.tree.db_uid,
                        expected_values=update.settings.database,
                    ),
                ),
            )
            for placed in update.placed_sites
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


def crdb_changes(*, update: CrdbSettingsUpdate) -> list[PlannedResource]:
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


def database_changes_on_every_site(*, update: CrdbSettingsUpdate) -> list[PlannedResource]:
    if not update.values_set_on_every_site.filled_field_names():
        return []
    return [
        PlannedResource(
            step_key=placed.site.keys.of(step_key=SITE_VALUES_STEP_KEY),
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=update.tree.name,
            uid=placed.tree.db_uid,
        )
        for placed in update.placed_sites
    ]


def changing_step_keys(*, update: CrdbSettingsUpdate) -> list[str]:
    settings_keys: list[str] = [] if update.reversible_settings.is_empty else [SETTINGS_STEP_KEY]
    shards_keys: list[str] = [IRREVERSIBLE_SETTINGS_STEP_KEY] if update.new_shards_count else []
    return [*settings_keys, *shards_keys]
