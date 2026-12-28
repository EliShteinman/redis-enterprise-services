from functools import partial
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import CrdbInstancesSnapshot, InstanceValues
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    LOCAL_DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    crdb_task_id,
)
from redis_enterprise_services.planning.role_permissions import (
    created_permission_fields,
)
from redis_enterprise_services.planning.site import Site, SiteKeys, Sites
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.user_resources import SiteUserResources
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbInput
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceInput
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput


class CrdbToCreate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    saga_id: str
    sites: Sites
    database: DatabaseToCreate
    settings: CrdbCreationSettings

    @property
    def coordinator(self) -> ClusterAddress:
        return self.sites.coordinator.address

    def task_id(self, *, step_key: str) -> str:
        return crdb_task_id(saga_id=self.saga_id, step_key=step_key)


class ActiveActiveSteps:
    def __init__(
        self,
        *,
        create_crdb: SagaStep[CreateCrdbInput, CreatedCrdb],
        find_local_instance: SagaStep[FindLocalCrdbInstanceInput, LocalCrdbInstance],
        update_instances: SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot],
        read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        database_body_builder: DatabaseCreationBodyBuilder,
    ) -> None:
        self.create_crdb: SagaStep[CreateCrdbInput, CreatedCrdb] = create_crdb
        self.find_local_instance: SagaStep[FindLocalCrdbInstanceInput, LocalCrdbInstance] = (
            find_local_instance
        )
        self.update_instances: SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot] = update_instances
        self.read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot] = read_crdb
        self.database_body_builder: DatabaseCreationBodyBuilder = database_body_builder

    def creation_step(self, *, crdb: CrdbToCreate) -> AnyPlannedStep:
        return PlannedStep(
            key=CRDB_STEP_KEY,
            step=self.create_crdb,
            build_input=partial(fixed_input, step_input=creation_input(crdb=crdb)),
        )

    def local_instance_step(self, *, site: Site) -> AnyPlannedStep:
        return PlannedStep(
            key=site.keys.of(step_key=LOCAL_DATABASE_STEP_KEY),
            step=self.find_local_instance,
            build_input=partial(local_instance_input, address=site.address),
        )

    def permissions_steps(
        self, *, crdb: CrdbToCreate, resources_by_site: list[SiteUserResources]
    ) -> list[AnyPlannedStep]:
        if not any(on_site.resources_of_users for on_site in resources_by_site):
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self.update_instances,
                build_input=partial(
                    crdb_permissions_input,
                    crdb=crdb,
                    resources_by_site=resources_by_site,
                ),
            )
        ]

    def read_crdb_step(self, *, crdb: CrdbToCreate) -> AnyPlannedStep:
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self.read_crdb,
            build_input=partial(
                read_crdb_input,
                crdb=crdb,
                expected_config=CrdbDatabaseConfig.sent_in(
                    body=self.database_body_builder(spec=crdb.database)
                ),
            ),
        )

    def existing_crdb_read_step(self, *, coordinator: ClusterAddress, guid: UUID) -> AnyPlannedStep:
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self.read_crdb,
            build_input=partial(
                fixed_input, step_input=ReadCrdbInput(coordinator=coordinator, guid=str(guid))
            ),
        )


def creation_input(*, crdb: CrdbToCreate) -> CreateCrdbInput:
    return CreateCrdbInput(
        coordinator=crdb.coordinator,
        members=crdb.sites.addresses,
        database=crdb.database,
        settings=crdb.settings,
        task_id=crdb.task_id(step_key=CRDB_STEP_KEY),
    )


def created_crdb_of(*, step_results: StepResults) -> CreatedCrdb:
    return step_results.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb)


def local_instance_of(*, step_results: StepResults, keys: SiteKeys) -> LocalCrdbInstance:
    return step_results.result_of(
        key=keys.of(step_key=LOCAL_DATABASE_STEP_KEY),
        result_type=LocalCrdbInstance,
    )


def local_database_uid(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).db_uid


def local_instance_id(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).instance_id


def local_instance_input(*, step_results: StepResults, address: ClusterAddress) -> FindLocalCrdbInstanceInput:
    return FindLocalCrdbInstanceInput(cluster=address, guid=created_crdb_of(step_results=step_results).guid)


def crdb_permissions_input(
    *, step_results: StepResults, crdb: CrdbToCreate, resources_by_site: list[SiteUserResources]
) -> UpdateCrdbInstancesInput:
    return UpdateCrdbInstancesInput(
        coordinator=crdb.coordinator,
        guid=created_crdb_of(step_results=step_results).guid,
        values_by_instance=permissions_by_instance(
            step_results=step_results, resources_by_site=resources_by_site
        ),
        task_id=crdb.task_id(step_key=PERMISSIONS_STEP_KEY),
    )


def permissions_by_instance(
    *, step_results: StepResults, resources_by_site: list[SiteUserResources]
) -> InstanceValues:
    return {
        local_instance_id(step_results=step_results, keys=on_site.site.keys): created_permission_fields(
            step_results=step_results, resources_of_users=on_site.resources_of_users
        )
        for on_site in resources_by_site
    }


def read_crdb_input(
    *, step_results: StepResults, crdb: CrdbToCreate, expected_config: CrdbDatabaseConfig
) -> ReadCrdbInput:
    return ReadCrdbInput(
        coordinator=crdb.coordinator,
        guid=created_crdb_of(step_results=step_results).guid,
        expected_config=expected_config,
        expected_settings=CrdbValues.model_validate(obj=crdb.settings.model_dump()),
    )
