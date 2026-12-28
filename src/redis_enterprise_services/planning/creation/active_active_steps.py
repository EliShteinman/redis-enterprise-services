from functools import partial
from uuid import UUID

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.dtos.steps.crdb_instances_snapshot import CrdbInstancesSnapshot
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.planning.creation.active_active_inputs import (
    CrdbToCreate,
    crdb_permissions_input,
    creation_input,
    local_instance_input,
    read_crdb_input,
)
from redis_enterprise_services.planning.keys import (
    CRDB_STEP_KEY,
    LOCAL_DATABASE_STEP_KEY,
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
)
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.user_resources import SiteUserResources
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbInput
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceInput
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput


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
