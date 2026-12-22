from functools import partial
from uuid import UUID

from pydantic import JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    LOCAL_DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    crdb_task_id,
)
from redis_enterprise_services.planning.role_permissions import (
    created_role_permissions,
    roles_permissions_values,
)
from redis_enterprise_services.planning.site import Site, SiteKeys
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.resources.cluster_object_body import without_fields
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbInput
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import (
    FindLocalCrdbInstanceInput,
    LocalCrdbInstance,
)
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import (
    CrdbInstancesSnapshot,
    UpdateCrdbInstancesInput,
)


class ActiveActiveSteps:
    def __init__(
        self,
        *,
        create_crdb: SagaStep[CreateCrdbInput, CreatedCrdb],
        find_local_instance: SagaStep[FindLocalCrdbInstanceInput, LocalCrdbInstance],
        update_instances: SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot],
        read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot],
        database_body_builder: CreationBodyBuilder[DatabaseToCreate],
    ) -> None:
        self.create_crdb: SagaStep[CreateCrdbInput, CreatedCrdb] = create_crdb
        self.find_local_instance: SagaStep[FindLocalCrdbInstanceInput, LocalCrdbInstance] = (
            find_local_instance
        )
        self.update_instances: SagaStep[UpdateCrdbInstancesInput, CrdbInstancesSnapshot] = update_instances
        self.read_crdb: SagaStep[ReadCrdbInput, CrdbConfigSnapshot] = read_crdb
        self.database_body_builder: CreationBodyBuilder[DatabaseToCreate] = database_body_builder

    def creation_step(
        self,
        *,
        saga_id: str,
        coordinator: ClusterAddress,
        members: list[ClusterAddress],
        database: DatabaseToCreate,
        settings: CrdbCreationSettings,
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=CRDB_STEP_KEY,
            step=self.create_crdb,
            build_input=partial(
                fixed_input,
                step_input=CreateCrdbInput(
                    coordinator=coordinator,
                    members=members,
                    database=database,
                    settings=settings,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=CRDB_STEP_KEY),
                ),
            ),
        )

    def local_instance_step(self, *, site: Site) -> AnyPlannedStep:
        return PlannedStep(
            key=site.keys.of(step_key=LOCAL_DATABASE_STEP_KEY),
            step=self.find_local_instance,
            build_input=partial(local_instance_input, address=site.address),
        )

    def permissions_steps(
        self,
        *,
        saga_id: str,
        coordinator: ClusterAddress,
        resources_of_users_by_site: list[tuple[Site, list[UserResources]]],
    ) -> list[AnyPlannedStep]:
        if not any(resources_of_users for _, resources_of_users in resources_of_users_by_site):
            return []
        return [
            PlannedStep(
                key=PERMISSIONS_STEP_KEY,
                step=self.update_instances,
                build_input=partial(
                    crdb_permissions_input,
                    coordinator=coordinator,
                    resources_of_users_by_site=resources_of_users_by_site,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=PERMISSIONS_STEP_KEY),
                ),
            )
        ]

    def read_crdb_step(
        self, *, coordinator: ClusterAddress, database: DatabaseToCreate, settings: CrdbCreationSettings
    ) -> AnyPlannedStep:
        return PlannedStep(
            key=READ_CRDB_STEP_KEY,
            step=self.read_crdb,
            build_input=partial(
                read_crdb_input,
                coordinator=coordinator,
                expected_config=without_fields(
                    fields=self.database_body_builder(spec=database), names=DATABASE_API.secret_fields
                ),
                expected_settings=settings,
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


def created_crdb_of(*, step_results: StepResults) -> CreatedCrdb:
    return step_results.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb)


def local_instance_of(*, step_results: StepResults, keys: SiteKeys) -> LocalCrdbInstance:
    return step_results.result_of(
        key=keys.of(step_key=LOCAL_DATABASE_STEP_KEY), result_type=LocalCrdbInstance
    )


def local_database_uid(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).db_uid


def local_instance_input(*, step_results: StepResults, address: ClusterAddress) -> FindLocalCrdbInstanceInput:
    return FindLocalCrdbInstanceInput(cluster=address, guid=created_crdb_of(step_results=step_results).guid)


def local_instance_id(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).instance_id


def crdb_permissions_input(
    *,
    step_results: StepResults,
    coordinator: ClusterAddress,
    resources_of_users_by_site: list[tuple[Site, list[UserResources]]],
    task_id: str,
) -> UpdateCrdbInstancesInput:
    return UpdateCrdbInstancesInput(
        coordinator=coordinator,
        guid=created_crdb_of(step_results=step_results).guid,
        values_by_instance=permissions_by_instance(
            step_results=step_results, resources_of_users_by_site=resources_of_users_by_site
        ),
        task_id=task_id,
    )


def permissions_by_instance(
    *, step_results: StepResults, resources_of_users_by_site: list[tuple[Site, list[UserResources]]]
) -> dict[int, dict[str, JsonValue]]:
    return {
        local_instance_id(step_results=step_results, keys=site.keys): roles_permissions_values(
            role_permissions=created_role_permissions(
                step_results=step_results, resources_of_users=resources_of_users
            )
        )
        for site, resources_of_users in resources_of_users_by_site
    }


def read_crdb_input(
    *,
    step_results: StepResults,
    coordinator: ClusterAddress,
    expected_config: dict[str, JsonValue],
    expected_settings: CrdbCreationSettings,
) -> ReadCrdbInput:
    return ReadCrdbInput(
        coordinator=coordinator,
        guid=created_crdb_of(step_results=step_results).guid,
        expected_config=expected_config,
        expected_settings=CrdbValues.model_validate(obj=expected_settings.model_dump()),
    )
