from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import InstanceValues
from redis_enterprise_services.planning.crdb_step_results import created_crdb_of, local_instance_id
from redis_enterprise_services.planning.creation_steps import roles_permissions_values
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY, PERMISSIONS_STEP_KEY, crdb_task_id
from redis_enterprise_services.planning.planned import SiteUserResources
from redis_enterprise_services.planning.site import Sites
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


def creation_input(*, crdb: CrdbToCreate) -> CreateCrdbInput:
    return CreateCrdbInput(
        coordinator=crdb.coordinator,
        members=crdb.sites.addresses,
        database=crdb.database,
        settings=crdb.settings,
        task_id=crdb.task_id(step_key=CRDB_STEP_KEY),
    )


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
        local_instance_id(step_results=step_results, keys=on_site.site.keys): DatabaseFields.model_validate(
            obj=roles_permissions_values(
                step_results=step_results, resources_of_users=on_site.resources_of_users
            )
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
        expected_settings=crdb.settings,
    )
