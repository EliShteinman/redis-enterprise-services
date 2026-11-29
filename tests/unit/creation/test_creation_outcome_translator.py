from unittest.mock import create_autospec

import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, DatabaseSettings
from redis_enterprise_services.config.redis_api.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.creation.creation_outcome_translator import CreationOutcomeTranslator
from redis_enterprise_services.creation.single_site_creation import PreparedCreation, SingleSiteCreation
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.cluster import ClusterType, Environment, RoleManagement
from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.name_availability import NameAvailability
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.request_rules import SpecRules
from redis_enterprise_services.planning.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord

USER_RESOURCES: UserResourcesSettings = UserResourcesSettings(
    acl_name_template="{database}-{user}-acl",
    role_name_template="{database}-{user}-role",
    role_management=RoleManagement.DB_VIEWER,
)


@pytest.fixture
def translator() -> CreationOutcomeTranslator[PreparedCreation]:
    return CreationOutcomeTranslator(
        kind=SingleSiteCreation(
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
            name_availability=create_autospec(spec=NameAvailability, instance=True),
            planner=create_autospec(spec=SingleSiteCreationPlanner, instance=True),
        ),
        errors=ErrorSettings.load(),
    )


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
REFUSED: str = "POST https://c1:9443/v1/bdbs was refused with status 400 (invalid_param)"
REJECTED_BY_CLUSTER: StepError = StepError(
    code="cluster_rejected_request",
    message=REFUSED,
    remote_code="invalid_param",
)
INTERRUPTION_ERROR: PublicError = PublicError(
    code=PublicErrorCode.INTERNAL_ERROR, kind=ErrorKind.NEEDS_INVESTIGATION, message="interrupted"
)
COMPENSATION_ERROR: StepError = StepError(
    code="unreadable_cluster_response",
    message="relay is down",
)


def step_record(
    *,
    key: str,
    status: StepStatus,
    uid: int | None = None,
    error: StepError | None = None,
    compensation_error: StepError | None = None,
) -> StepRecord:
    result: JsonValue = None if uid is None else {"uid": uid, "name": key, "action_uid": None, "fields": {}}
    return StepRecord(
        key=key,
        kind=StepKind.COMPENSATABLE,
        status=status,
        result=result,
        error=error,
        compensation_error=compensation_error,
    )


def translated_operation(
    *,
    translator: CreationOutcomeTranslator[PreparedCreation],
    status: SagaStatus,
    steps: list[StepRecord],
    stopped_at: str,
) -> Operation:
    return translator.operation_from_ended_record(
        trace_id="trace-1",
        prepared_creation=PREPARED_CREATION,
        record=SagaRecord(saga_id="trace-1", status=status, steps=steps, stopped_at=stopped_at),
        interruption_error=INTERRUPTION_ERROR,
    )


def test_a_rolled_back_creation_reports_the_cluster_error_of_the_step_that_stopped_it(
    translator: CreationOutcomeTranslator[PreparedCreation],
) -> None:
    operation: Operation = translated_operation(
        translator=translator,
        status=SagaStatus.ROLLED_BACK,
        steps=[
            step_record(key="database", status=StepStatus.COMPENSATED, uid=7, error=REJECTED_BY_CLUSTER),
            step_record(key="acl/app", status=StepStatus.PENDING),
        ],
        stopped_at="database",
    )

    assert (operation.error, operation.not_rolled_back) == (
        PublicError(
            code=PublicErrorCode.CLUSTER_REQUEST_FAILED,
            kind=ErrorKind.KNOWN_FAILURE,
            message=REFUSED,
            cluster_url="https://c1:9443",
            cluster_error_code="invalid_param",
        ),
        [],
    )


def test_a_creation_that_needs_intervention_lists_what_was_not_rolled_back(
    translator: CreationOutcomeTranslator[PreparedCreation],
) -> None:
    operation: Operation = translated_operation(
        translator=translator,
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[
            step_record(key="database", status=StepStatus.DONE, uid=7),
            step_record(
                key="acl/app",
                status=StepStatus.COMPENSATION_FAILED,
                uid=11,
                error=REJECTED_BY_CLUSTER,
                compensation_error=COMPENSATION_ERROR,
            ),
            step_record(key="role/app", status=StepStatus.COMPENSATED, uid=12),
            step_record(key="user/app", status=StepStatus.FAILED, error=REJECTED_BY_CLUSTER),
        ],
        stopped_at="user/app",
    )

    assert operation.not_rolled_back == [
        RemainingResource(
            cluster_url="https://c1:9443",
            resource_type=ResourceType.DATABASE,
            name="orders",
            uid=7,
            last_error=None,
        ),
        RemainingResource(
            cluster_url="https://c1:9443",
            resource_type=ResourceType.ACL,
            name="orders-app-acl",
            uid=11,
            last_error="cluster_unavailable: relay is down",
        ),
    ]


def test_the_permissions_left_behind_report_the_database_uid(
    translator: CreationOutcomeTranslator[PreparedCreation],
) -> None:
    operation: Operation = translated_operation(
        translator=translator,
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[
            step_record(key="database", status=StepStatus.DONE, uid=7),
            step_record(key="acl/app", status=StepStatus.DONE, uid=11),
            step_record(key="role/app", status=StepStatus.DONE, uid=12),
            step_record(key="user/app", status=StepStatus.DONE, uid=13),
            step_record(key="permissions", status=StepStatus.UNRESOLVED, error=REJECTED_BY_CLUSTER),
        ],
        stopped_at="permissions",
    )

    assert operation.not_rolled_back is not None and operation.not_rolled_back[-1].uid == 7


def test_an_interrupted_creation_reports_an_internal_error(
    translator: CreationOutcomeTranslator[PreparedCreation],
) -> None:
    operation: Operation = translated_operation(
        translator=translator,
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[step_record(key="database", status=StepStatus.UNRESOLVED)],
        stopped_at="database",
    )

    assert operation.error == INTERRUPTION_ERROR
