from unittest.mock import ANY, MagicMock, create_autospec

import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, DatabaseSettings
from redis_enterprise_services.config.redis_api.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.creation_execution import CreationExecution
from redis_enterprise_services.creation.creation_outcome_translator import CreationOutcomeTranslator
from redis_enterprise_services.creation.single_site_creation import PreparedCreation, SingleSiteCreation
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.cluster import ClusterType, Environment, RoleManagement
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.planning import NameTakenError
from redis_enterprise_services.exceptions.saga import InvalidPlanError, ResourcesLockedError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import (
    DatabasePermissionResult,
    DatabaseResult,
)
from redis_enterprise_services.planning.name_availability import NameAvailability
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.request_rules import SpecRules
from redis_enterprise_services.planning.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor

PREPARED_CREATION: PreparedCreation = PreparedCreation(
    cluster=ConfiguredCluster(
        fqdn="c1",
        network="net-a",
        environment=Environment.DEV,
        site="ny",
        type=ClusterType.GENERIC,
        api_url="https://c1:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-user-secret"),
        database_override_levels=[],
    ),
    spec=DatabaseSpec(
        database=NewDatabase(name="orders", memory_size=104857600),
        users=[DatabaseUserSpec(name="app", password="p1-passw0rd", acl_rule="+@all ~orders:*")],
    ),
)
USER_RESOURCES: UserResourcesSettings = UserResourcesSettings(
    acl_name_template="{database}-{user}-acl",
    role_name_template="{database}-{user}-role",
    role_management=RoleManagement.DB_VIEWER,
)
UID_BY_STEP_KEY: dict[str, int] = {
    "database": 7,
    "acl/app": 11,
    "role/app": 12,
    "user/app": 13,
    "permissions": 7,
}
FIELDS_BY_STEP_KEY: dict[str, dict[str, JsonValue]] = {
    "acl/app": {"uid": 11, "name": "orders-app-acl", "acl": "+@all ~orders:*"},
    "role/app": {"uid": 12, "name": "orders-app-role"},
    "user/app": {"uid": 13, "name": "app", "role_uids": [12]},
}
ENDPOINT: dict[str, JsonValue] = {"dns_name": "redis-12000.c1", "port": 12000, "addr": ["10.0.0.5"]}
READ_BACK_VALUES: dict[str, JsonValue] = {
    **{name: f"stored {name}" for name in NewDatabase.model_fields},
    "name": "orders",
    "memory_size": 104857700,
    "uid": 7,
    "status": "active",
    "endpoints": [ENDPOINT],
}


def step_result(*, key: str, uid: int) -> dict[str, JsonValue]:
    fields: dict[str, JsonValue] = FIELDS_BY_STEP_KEY.get(key, {})
    return {"uid": uid, "name": fields.get("name", key), "action_uid": None, "fields": fields}


def saga_record_with_every_step_done(*, status: SagaStatus) -> SagaRecord:
    return saga_record_with_steps(status=status, step_status=StepStatus.DONE)


def saga_record_with_steps(*, status: SagaStatus, step_status: StepStatus) -> SagaRecord:
    return SagaRecord(
        saga_id="trace-1",
        status=status,
        steps=[
            *(
                StepRecord(
                    key=key,
                    kind=StepKind.COMPENSATABLE,
                    status=step_status,
                    result=step_result(key=key, uid=uid),
                )
                for key, uid in UID_BY_STEP_KEY.items()
            ),
            StepRecord(
                key="read-database",
                kind=StepKind.COMPENSATABLE,
                status=step_status,
                result={"values": READ_BACK_VALUES, "cluster_state_id": 3},
            ),
        ],
    )


class ExecutionHarness:
    def __init__(self) -> None:
        errors: ErrorSettings = ErrorSettings.load()
        self.name_availability: MagicMock = create_autospec(spec=NameAvailability, instance=True)
        self.saga_executor: MagicMock = create_autospec(spec=SagaExecutor, instance=True)
        self.operation_store: MagicMock = create_autospec(spec=OperationStore, instance=True)
        self.planner: MagicMock = create_autospec(spec=SingleSiteCreationPlanner, instance=True)
        kind: SingleSiteCreation = SingleSiteCreation(
            spec_rules=SpecRules(
                database_name_limit=RedisNamesSettings.load().database,
                resource_naming=UserResourceNaming(settings=USER_RESOURCES),
                redis_names=RedisNamesSettings.load(),
                redis_rules=RedisRulesSettings.load(),
            ),
            cluster_api=ClusterApiSettings.load(),
            database=DatabaseSettings.load(),
            resource_naming=UserResourceNaming(settings=USER_RESOURCES),
            clusters=[],
            database_defaults=create_autospec(spec=DatabaseDefaults, instance=True),
            name_availability=self.name_availability,
            planner=self.planner,
        )
        self.execution: CreationExecution[PreparedCreation] = CreationExecution(
            kind=kind,
            saga_executor=self.saga_executor,
            outcome_translator=CreationOutcomeTranslator(kind=kind, errors=ErrorSettings.load()),
            operation_store=self.operation_store,
            errors=errors,
        )

    def run_and_save(self) -> Operation:
        return self.execution.run_and_save(trace_id="trace-1", prepared_creation=PREPARED_CREATION)


@pytest.fixture
def harness() -> ExecutionHarness:
    return ExecutionHarness()


@pytest.fixture
def created(harness: ExecutionHarness) -> DatabaseResult:
    harness.saga_executor.run.return_value = saga_record_with_every_step_done(status=SagaStatus.SUCCEEDED)
    database: DatabaseResult | ActiveActiveDatabaseResult | None = harness.run_and_save().database
    assert isinstance(database, DatabaseResult)
    return database


def test_the_top_of_the_tree_comes_from_the_read_back_not_the_request(created: DatabaseResult) -> None:
    assert (created.name, created.memory_size) == ("orders", 104857700)


def test_a_created_database_is_reported_as_single_site(created: DatabaseResult) -> None:
    assert created.kind == "single_site"


def test_a_created_database_names_its_cluster_by_its_fqdn(created: DatabaseResult) -> None:
    assert created.cluster.cluster == PREPARED_CREATION.cluster.fqdn


def test_a_created_database_returns_the_endpoints_the_cluster_reported(created: DatabaseResult) -> None:
    assert created.cluster.access.model_dump()["endpoints"] == [ENDPOINT]


def test_a_created_database_returns_every_creation_field_as_the_cluster_stored_it(
    created: DatabaseResult,
) -> None:
    assert created.cluster.db.settings == {name: READ_BACK_VALUES[name] for name in NewDatabase.model_fields}


def test_each_user_comes_back_with_its_acl_and_role_as_one_permission(created: DatabaseResult) -> None:
    assert created.cluster.db.permissions == [
        DatabasePermissionResult(
            user_uid=13,
            user_name="app",
            user_password="p1-passw0rd",
            acl_uid=11,
            acl_rule="+@all ~orders:*",
            role_uid=12,
            role_name="orders-app-role",
        )
    ]


@pytest.mark.parametrize(
    argnames=("status", "step_status"),
    argvalues=[
        (SagaStatus.ROLLED_BACK, StepStatus.COMPENSATED),
        (SagaStatus.REQUIRES_MANUAL_INTERVENTION, StepStatus.COMPENSATION_FAILED),
    ],
)
def test_a_failed_saga_ends_with_its_status_and_no_database(
    harness: ExecutionHarness, status: SagaStatus, step_status: StepStatus
) -> None:
    harness.saga_executor.run.return_value = saga_record_with_steps(status=status, step_status=step_status)

    operation: Operation = harness.run_and_save()

    assert (operation.status.value, operation.database) == (status.value, None)


def test_taken_names_reject_the_creation_before_the_saga_runs(harness: ExecutionHarness) -> None:
    harness.saga_executor.run.side_effect = NameTakenError(message="database orders exists on c1")

    operation: Operation = harness.run_and_save()

    assert (operation.status, operation.error and operation.error.code) == (
        OperationStatus.REJECTED,
        "name_taken",
    )


def test_an_internal_error_before_the_saga_runs_is_rejected_with_the_fixed_message(
    harness: ExecutionHarness,
) -> None:
    harness.saga_executor.run.side_effect = InvalidPlanError(message="details of the plan")

    operation: Operation = harness.run_and_save()

    assert operation.error is not None and operation.error.message == "internal error"


def test_an_unexpected_error_before_the_saga_runs_shows_its_type_without_its_text(
    harness: ExecutionHarness,
) -> None:
    harness.saga_executor.run.side_effect = RuntimeError("bug in planning")

    operation: Operation = harness.run_and_save()

    assert (
        operation.error is not None and operation.error.message == "internal error: unexpected RuntimeError"
    )


@pytest.mark.parametrize(
    argnames="executor_result",
    argvalues=[
        saga_record_with_every_step_done(status=SagaStatus.SUCCEEDED),
        ResourcesLockedError(message="orders is locked"),
    ],
)
def test_the_final_operation_is_stored(
    harness: ExecutionHarness, executor_result: SagaRecord | RedisEnterpriseServicesError
) -> None:
    harness.saga_executor.run.side_effect = [executor_result]

    operation: Operation = harness.run_and_save()

    harness.operation_store.save.assert_called_once_with(operation=operation)


def test_an_unexpected_error_before_the_saga_starts_rejects_the_operation(harness: ExecutionHarness) -> None:
    harness.planner.plan.side_effect = RuntimeError("bug")

    operation: Operation = harness.run_and_save()

    assert (operation.status, operation.error and operation.error.code) == (
        OperationStatus.REJECTED,
        "internal_error",
    )


def succeeded_record_with_an_unreadable_read_back() -> SagaRecord:
    record: SagaRecord = saga_record_with_every_step_done(status=SagaStatus.SUCCEEDED)
    record.step(key="read-database").result = {"values": {}, "cluster_state_id": 3}
    return record


def test_a_result_that_cannot_be_translated_needs_manual_intervention(harness: ExecutionHarness) -> None:
    harness.saga_executor.run.return_value = succeeded_record_with_an_unreadable_read_back()

    operation: Operation = harness.run_and_save()

    assert (operation.status, operation.error and operation.error.code) == (
        OperationStatus.REQUIRES_MANUAL_INTERVENTION,
        "internal_error",
    )


def test_a_succeeded_saga_whose_result_cannot_be_built_lists_what_it_created(
    harness: ExecutionHarness,
) -> None:
    harness.saga_executor.run.return_value = succeeded_record_with_an_unreadable_read_back()

    operation: Operation = harness.run_and_save()

    assert operation.not_rolled_back is not None
    assert [(remaining.resource_type, remaining.uid) for remaining in operation.not_rolled_back] == [
        ("database", 7),
        ("acl", 11),
        ("role", 12),
        ("user", 13),
        ("permissions", 7),
    ]


def test_the_check_before_start_looks_for_taken_names(harness: ExecutionHarness) -> None:
    harness.saga_executor.run.return_value = saga_record_with_every_step_done(status=SagaStatus.SUCCEEDED)

    harness.run_and_save()
    harness.saga_executor.run.call_args.kwargs["check_before_start"]()

    harness.name_availability.ensure_free.assert_called_once_with(
        clusters=[PREPARED_CREATION.cluster], requested_names=ANY
    )
