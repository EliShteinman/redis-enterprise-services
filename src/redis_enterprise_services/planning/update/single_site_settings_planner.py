import logging
from functools import partial
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.consts.databases import IRREVERSIBLE_DATABASE_FIELDS
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    IRREVERSIBLE_SETTINGS_STEP_KEY,
    READ_DATABASE_STEP_KEY,
    READ_PERMISSIONS_STEP_KEY,
    SETTINGS_STEP_KEY,
    lock_keys,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.step_inputs import fixed_input
from redis_enterprise_services.planning.update.permissions.permission_sources import (
    HeldPermission,
    PermissionSource,
)
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.steps.read_database import ReadDatabaseInput
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput

logger: logging.Logger = logging.getLogger(name=__name__)

type DatabaseUpdateStep = SagaStep[UpdateDatabaseInput, DatabaseFieldsSnapshot]


class SettingsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: DatabaseTree
    values: DatabaseFields

    @property
    def reversible_values(self) -> DatabaseFields:
        return self.values.without(names=sorted(IRREVERSIBLE_DATABASE_FIELDS))

    @property
    def irreversible_values(self) -> DatabaseFields:
        return self.values.with_only_fields(names=sorted(IRREVERSIBLE_DATABASE_FIELDS))


class SingleSiteSettingsPlanner:
    def __init__(
        self,
        *,
        update_database: DatabaseUpdateStep,
        update_database_irreversibly: DatabaseUpdateStep,
        read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot],
        permissions_steps: PermissionsSteps,
    ) -> None:
        self._update_database: DatabaseUpdateStep = update_database
        self._update_database_irreversibly: DatabaseUpdateStep = update_database_irreversibly
        self._read_database_after_pivot: SagaStep[ReadDatabaseInput, DatabaseFieldsSnapshot] = (
            read_database_after_pivot
        )
        self._permissions_steps: PermissionsSteps = permissions_steps

    def plan(self, *, update: SettingsUpdate) -> SagaPlan:
        steps: list[AnyPlannedStep] = [
            *self._reversible_steps(update=update),
            self._read_permissions_step(update=update),
            *self._irreversible_steps(update=update),
            self._read_database_step(update=update),
        ]
        logger.info(
            msg=f"updating the settings of {update.tree.name} on {update.site.cluster.fqdn} plans "
            f"{len(steps)} steps"
        )
        return SagaPlan(
            steps=steps,
            lock_keys=lock_keys(
                clusters=[update.site.cluster], database_name=update.tree.name, user_names=[]
            ),
        )

    def planned_changes(self, *, update: SettingsUpdate) -> list[PlannedResource]:
        return [
            PlannedResource(
                step_key=step_key,
                cluster_url=update.site.cluster.api_url,
                resource_type=ClusterResourceKind.DATABASE,
                name=update.tree.name,
                uid=update.tree.db_uid,
            )
            for step_key, values in settings_steps_values(update=update).items()
            if values.filled_field_names()
        ]

    def _reversible_steps(self, *, update: SettingsUpdate) -> list[AnyPlannedStep]:
        if not update.reversible_values.filled_field_names():
            return []
        return [
            self._database_update_step(
                key=SETTINGS_STEP_KEY,
                step=self._update_database,
                update=update,
                values=update.reversible_values,
            )
        ]

    def _irreversible_steps(self, *, update: SettingsUpdate) -> list[AnyPlannedStep]:
        if not update.irreversible_values.filled_field_names():
            return []
        return [
            self._database_update_step(
                key=IRREVERSIBLE_SETTINGS_STEP_KEY,
                step=self._update_database_irreversibly,
                update=update,
                values=update.irreversible_values,
            )
        ]

    def _database_update_step(
        self, *, key: str, step: DatabaseUpdateStep, update: SettingsUpdate, values: DatabaseFields
    ) -> AnyPlannedStep:
        step_input: UpdateDatabaseInput = UpdateDatabaseInput(
            cluster=update.site.address, uid=update.tree.db_uid, values=values
        )
        return PlannedStep(key=key, step=step, build_input=partial(fixed_input, step_input=step_input))

    def _read_permissions_step(self, *, update: SettingsUpdate) -> AnyPlannedStep:
        return self._permissions_steps.read_permissions_step(
            key=READ_PERMISSIONS_STEP_KEY,
            address=update.site.address,
            sources=[held_permission(user=user) for user in update.tree.permissions],
        )

    def _read_database_step(self, *, update: SettingsUpdate) -> AnyPlannedStep:
        step_input: ReadDatabaseInput = ReadDatabaseInput(
            cluster=update.site.address, uid=update.tree.db_uid, expected_values=update.values
        )
        return PlannedStep(
            key=READ_DATABASE_STEP_KEY,
            step=self._read_database_after_pivot,
            build_input=partial(fixed_input, step_input=step_input),
        )


def settings_steps_values(*, update: SettingsUpdate) -> dict[str, DatabaseFields]:
    return {
        SETTINGS_STEP_KEY: update.reversible_values,
        IRREVERSIBLE_SETTINGS_STEP_KEY: update.irreversible_values,
    }


def held_permission(*, user: UserTree) -> PermissionSource:
    return HeldPermission(
        permission=WantedPermission(
            user_uid=user.user_uid, role_uid=user.role_uid, acl_uid=user.acl_uid, acl_rule=None
        )
    )
