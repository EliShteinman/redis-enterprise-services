from pydantic import JsonValue, ValidationError

from redis_enterprise_services.commands.database_results import created_uid_or_none, database_cluster_result
from redis_enterprise_services.commands.step_errors import public_code_and_message
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.databases.models import DatabaseFieldsSnapshot
from redis_enterprise_services.enums.saga import StepKind, StepStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import (
    DatabaseClusterResult,
    DatabasePermissionResult,
)
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY, READ_PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.planned_change import PlannedChange
from redis_enterprise_services.planning.update.single_site_permissions_planner import KeyOf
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
    endpoints_field: str,
    key_of: KeyOf,
) -> DatabaseClusterResult:
    return database_cluster_result(
        cluster=cluster,
        database=database_read(record=record, key_of=key_of),
        endpoints_field=endpoints_field,
        permissions=[
            DatabasePermissionResult(**read.model_dump(), user_password=passwords_set.get(user.name))
            for read, user in zip(
                PermissionsSnapshot.model_validate(
                    obj=record.step(key=key_of(step_key=READ_PERMISSIONS_STEP_KEY)).result
                ).permissions,
                users,
                strict=True,
            )
        ],
    )


def database_read(*, record: SagaRecord, key_of: KeyOf) -> dict[str, JsonValue]:
    return DatabaseFieldsSnapshot.model_validate(
        obj=record.step(key=key_of(step_key=READ_DATABASE_STEP_KEY)).result
    ).values


def passwords_set_by_the_update(
    *,
    users: list[DesiredUser],
    added_names: set[str],
    password_changes: list[PlannedChange],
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


def changes_not_undone(
    *, changes: list[PlannedChange], record: SagaRecord, errors: ErrorSettings
) -> list[RemainingResource]:
    by_step_key: dict[str, PlannedChange] = {change.step_key: change for change in changes}
    return [
        remaining(
            change=by_step_key[step.key],
            uid=uid_of(change=by_step_key[step.key], record=record),
            step=step,
            errors=errors,
        )
        for step in record.not_rolled_back_steps()
        if step.key in by_step_key and has_changed(change=by_step_key[step.key], step=step)
    ]


def changes_not_done(
    *, changes: list[PlannedChange], record: SagaRecord, errors: ErrorSettings
) -> list[RemainingResource]:
    steps: list[StepRecord] = [record.step(key=change.step_key) for change in changes]
    return [
        remaining(change=change, uid=change.uid, step=step, errors=errors)
        for change, step in zip(changes, steps, strict=True)
        if step.status is not StepStatus.DONE
    ]


def uid_of(*, change: PlannedChange, record: SagaRecord) -> int | None:
    if change.uid is not None:
        return change.uid
    return created_uid_or_none(record=record, step_key=change.step_key)


def has_changed(*, change: PlannedChange, step: StepRecord) -> bool:
    if change.new_acl_rule is None:
        return True
    try:
        return AclRuleSnapshot.model_validate(obj=step.result).old_rule != change.new_acl_rule
    except ValidationError:
        return True


def remaining(
    *, change: PlannedChange, uid: int | None, step: StepRecord, errors: ErrorSettings
) -> RemainingResource:
    return RemainingResource(
        cluster_url=change.cluster.api_url,
        resource_type=change.resource_type,
        name=change.name,
        uid=uid,
        crdb_guid=change.crdb_guid,
        last_error=public_code_and_message(errors=errors, error=step.last_error()),
    )
