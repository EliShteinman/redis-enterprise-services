from pydantic import JsonValue, ValidationError

from redis_enterprise_services.commands.database_results import database_cluster_result
from redis_enterprise_services.commands.remaining_resources import remaining_of, steps_still_applied
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.saga import StepKind, StepStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import (
    DatabaseClusterResult,
    DatabasePermissionResult,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, READ_PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import SiteKeys
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.steps.permissions.read_permissions import PermissionsSnapshot
from redis_enterprise_services.steps.permissions.update_acl import AclRuleSnapshot

ROLLBACK_STEP_STATUSES: frozenset[StepStatus] = frozenset(
    {StepStatus.COMPENSATING, StepStatus.COMPENSATED, StepStatus.COMPENSATION_FAILED}
)


def updated_cluster_result(
    *,
    cluster: ConfiguredCluster,
    record: SagaRecord,
    users: list[DesiredUser],
    passwords_set: dict[str, str],
    keys: SiteKeys,
) -> DatabaseClusterResult:
    return database_cluster_result(
        cluster=cluster,
        database=database_read(record=record, keys=keys),
        permissions=[
            DatabasePermissionResult(**read.model_dump(), user_password=passwords_set.get(user.name))
            for read, user in zip(
                PermissionsSnapshot.model_validate(
                    obj=record.step(key=keys.of(step_key=READ_PERMISSIONS_STEP_KEY)).result
                ).permissions,
                users,
                strict=True,
            )
        ],
    )


def database_read(*, record: SagaRecord, keys: SiteKeys) -> dict[str, JsonValue]:
    return DatabaseFieldsSnapshot.model_validate(
        obj=record.step(key=keys.of(step_key=READ_DATABASE_STEP_KEY)).result
    ).values


def passwords_set_by_the_update(
    *,
    users: list[DesiredUser],
    added_names: set[str],
    password_changes: list[PlannedResource],
    record: SagaRecord,
) -> dict[str, str]:
    set_by_step: set[str] = {
        change.name
        for change in password_changes
        if record.step(key=change.step_key).status is StepStatus.DONE
    }
    return {
        user.name: user.password
        for user in users
        if user.password is not None and (user.name in added_names or user.name in set_by_step)
    }


def stopped_in_the_irreversible_part(*, record: SagaRecord) -> bool:
    stopped: StepRecord | None = record.stopped_step()
    return stopped is not None and stopped.kind is StepKind.RETRIABLE and not a_rollback_ran(record=record)


def a_rollback_ran(*, record: SagaRecord) -> bool:
    return any(step.status in ROLLBACK_STEP_STATUSES for step in record.steps)


def remaining_not_undone(
    *, changes: list[PlannedResource], new_acl_rules: dict[str, str], record: SagaRecord
) -> list[RemainingResource]:
    return remaining_of(
        step_records=[
            step_record
            for step_record in steps_still_applied(planned=changes, record=record)
            if has_changed(step=step_record.step, new_acl_rule=new_acl_rules.get(step_record.step.key))
        ],
        record=record,
    )


def has_changed(*, step: StepRecord, new_acl_rule: str | None) -> bool:
    if new_acl_rule is None:
        return True
    try:
        return AclRuleSnapshot.model_validate(obj=step.result).old_rule != new_acl_rule
    except ValidationError:
        return True
