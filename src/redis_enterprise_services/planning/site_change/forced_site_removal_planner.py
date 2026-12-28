import logging
from functools import partial

from redis_enterprise_services.dtos.steps.removed_instance import RemovedInstance
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.keys import REMOVE_INSTANCE_STEP_KEY, crdb_task_id
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import PlacedSite
from redis_enterprise_services.planning.site_change.site_reads import unchanged_sites_reads
from redis_enterprise_services.planning.site_change.site_removal_planner import (
    SiteRemoval,
    removal_lock_keys,
    removed_instance_resource,
)
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.crdb.force_remove_crdb_instance import ForceRemoveCrdbInstanceInput

logger: logging.Logger = logging.getLogger(name=__name__)


class ForcedSiteRemovalPlanner:
    def __init__(
        self,
        *,
        force_remove_instance: SagaStep[ForceRemoveCrdbInstanceInput, RemovedInstance],
        creation_steps: CreationSteps,
        active_active_steps: ActiveActiveSteps,
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._force_remove_instance: SagaStep[ForceRemoveCrdbInstanceInput, RemovedInstance] = (
            force_remove_instance
        )
        self._creation_steps: CreationSteps = creation_steps
        self._active_active_steps: ActiveActiveSteps = active_active_steps
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, saga_id: str, removal: SiteRemoval) -> SagaPlan:
        steps: list[AnyPlannedStep] = [
            *unchanged_sites_reads(
                sites=removal.remaining,
                creation_steps=self._creation_steps,
                permissions_steps=self._permissions_steps,
            ),
            self._active_active_steps.existing_crdb_read_step(
                coordinator=removal.first_remaining_site.address, guid=removal.tree.crdb_guid
            ),
            self._force_remove_instance_step(saga_id=saga_id, removal=removal),
        ]
        logger.info(
            msg=f"removing {removal.leaving_site.cluster.fqdn} by force from Active-Active "
            f"{removal.tree.name} plans {len(steps)} steps"
        )
        return SagaPlan(steps=steps, lock_keys=removal_lock_keys(removal=removal))

    def planned_resources(self, *, removal: SiteRemoval) -> list[PlannedResource]:
        return [removed_instance_resource(removal=removal)]

    def _force_remove_instance_step(self, *, saga_id: str, removal: SiteRemoval) -> AnyPlannedStep:
        leaving: PlacedSite = removal.leaving
        return PlannedStep(
            key=REMOVE_INSTANCE_STEP_KEY,
            step=self._force_remove_instance,
            build_input=partial(
                fixed_input,
                step_input=ForceRemoveCrdbInstanceInput(
                    coordinator=removal.first_remaining_site.address,
                    guid=str(removal.tree.crdb_guid),
                    instance_id=leaving.tree.instance_id,
                    task_id=crdb_task_id(saga_id=saga_id, step_key=REMOVE_INSTANCE_STEP_KEY),
                ),
            ),
        )
