from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiSettings, DatabaseSettings
from redis_enterprise_services.config.redis_api.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.name_availability import NameAvailability, RequestedName
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
    UpdateDatabaseTarget,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    PreparedPermissionsUpdate,
    SingleSitePermissionsUpdate,
)

CLUSTER: ConfiguredCluster = ConfiguredCluster(
    fqdn="cluster-a.net-a",
    network="net-a",
    environment=Environment.PROD,
    site="ny",
    type=ClusterType.GENERIC,
    api_url="https://cluster-a.net-a:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
    default_user_password=SecretStr("default-secret"),
    database_override_levels=[],
)
NAMING: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())
TREE: DatabaseTree = DatabaseTree(
    db_uid=7,
    name="orders",
    permissions=[
        UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9),
        UserTree(user_uid=13, user_name="keep", role_uid=5, role_name="orders-keep-role", acl_uid=10),
        UserTree(user_uid=14, user_name="old", role_uid=6, role_name="orders-old-role", acl_uid=11),
    ],
)
APP_PASSWORD: str = "N3w-Passw0rd"
NEW_PASSWORD: str = "Fr3sh-Passw0rd"
USERS: list[DesiredUser] = [
    DesiredUser(name="app", acl_rule="+@all ~orders:*", password=APP_PASSWORD),
    DesiredUser(name="keep", acl_rule="+@read ~orders:*"),
    DesiredUser(name="new", acl_rule="+@read ~orders:*", password=NEW_PASSWORD),
]
PREPARED: PreparedPermissionsUpdate = PreparedPermissionsUpdate(cluster=CLUSTER, tree=TREE, users=USERS)


def step_mock(*, step_type: type, kind: StepKind) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=kind)


@pytest.fixture
def tree_check() -> MagicMock:
    return create_autospec(spec=DatabaseTreeCheck, instance=True)


@pytest.fixture
def name_availability() -> MagicMock:
    return create_autospec(spec=NameAvailability, instance=True)


@pytest.fixture
def kind(tree_check: MagicMock, name_availability: MagicMock) -> SingleSitePermissionsUpdate:
    compensatable: StepKind = StepKind.COMPENSATABLE
    retriable: StepKind = StepKind.RETRIABLE
    return SingleSitePermissionsUpdate(
        clusters=[CLUSTER],
        target_resolver=ClusterTargetResolver(credentials_by_api_url={CLUSTER.api_url: CLUSTER.credentials}),
        users_rules=DesiredUsersRules(
            resource_naming=NAMING,
            redis_names=RedisNamesSettings.load(),
            redis_rules=RedisRulesSettings.load(),
        ),
        tree_check=tree_check,
        name_availability=name_availability,
        resource_naming=NAMING,
        planner=SingleSitePermissionsPlanner(
            resource_naming=NAMING,
            creation_steps=CreationSteps(
                create_database=step_mock(step_type=CreateResourceStep, kind=compensatable),
                create_acl=step_mock(step_type=CreateResourceStep, kind=compensatable),
                create_role=step_mock(step_type=CreateResourceStep, kind=compensatable),
                create_user=step_mock(step_type=CreateResourceStep, kind=compensatable),
                update_database=step_mock(step_type=UpdateDatabaseStep, kind=compensatable),
                read_database=step_mock(step_type=ReadDatabaseStep, kind=compensatable),
                role_management=UserResourcesSettings.load().role_management,
                roles_permissions_field="roles_permissions",
            ),
            permissions_steps=PermissionsSteps(
                update_acl=step_mock(step_type=UpdateAclStep, kind=compensatable),
                read_permissions=step_mock(step_type=ReadPermissionsStep, kind=compensatable),
                set_password=step_mock(step_type=SetUserPasswordStep, kind=retriable),
                roles_permissions_field="roles_permissions",
            ),
            deletion_planner=SingleSiteDeletionPlanner(
                delete_database=step_mock(step_type=DeleteDatabaseStep, kind=StepKind.PIVOT),
                delete_user=step_mock(step_type=DeleteResourceStep, kind=retriable),
                delete_role=step_mock(step_type=DeleteResourceStep, kind=retriable),
                delete_acl=step_mock(step_type=DeleteResourceStep, kind=retriable),
                resource_naming=NAMING,
                lock_key_templates=LockKeyTemplates(),
            ),
            lock_key_templates=LockKeyTemplates(),
        ),
        fields=ClusterApiSettings.load().fields,
        endpoints_field=DatabaseSettings.load().endpoints_field,
    )


def created(*, uid: int, name: str) -> JsonValue:
    return {"uid": uid, "name": name, "fields": {"uid": uid, "name": name}, "action_uid": None}


def read_permission(*, user_uid: int, user_name: str, role_uid: int, acl_uid: int, rule: str) -> JsonValue:
    return {
        "user_uid": user_uid,
        "user_name": user_name,
        "role_uid": role_uid,
        "role_name": f"orders-{user_name}-role",
        "acl_uid": acl_uid,
        "acl_rule": rule,
    }


RESULT_BY_STEP_KEY: dict[str, JsonValue] = {
    "acl/new": created(uid=21, name="orders-new-acl"),
    "role/new": created(uid=22, name="orders-new-role"),
    "user/new": created(uid=23, name="new"),
    "update-acl/app": {"uid": 9, "name": "orders-app-acl", "old_rule": "+@read ~orders:*"},
    "update-acl/keep": {"uid": 10, "name": "orders-keep-acl", "old_rule": "+@read ~orders:*"},
    "permissions": {"values": {"roles_permissions": []}, "cluster_state_id": 1},
    "read-database": {
        "values": {
            **NewDatabase(name="orders", memory_size=104857600).model_dump(mode="json"),
            "uid": 7,
            "endpoints": [{"dns_name": "redis-12000.cluster-a.net-a", "port": 12000, "addr": ["10.0.0.1"]}],
        },
        "cluster_state_id": 2,
    },
    "read-permissions": {
        "permissions": [
            read_permission(user_uid=12, user_name="app", role_uid=4, acl_uid=9, rule="+@all ~orders:*"),
            read_permission(user_uid=13, user_name="keep", role_uid=5, acl_uid=10, rule="+@read ~orders:*"),
            read_permission(user_uid=23, user_name="new", role_uid=22, acl_uid=21, rule="+@read ~orders:*"),
        ]
    },
    "password/app": {"uid": 12, "name": "app"},
}
SLOW: StepError = StepError(code="cluster_action_timeout", message="slow")


def record(
    *,
    kind: SingleSitePermissionsUpdate,
    status: SagaStatus,
    stopped_at: str | None,
    statuses: dict[str, StepStatus],
) -> SagaRecord:
    steps: list[StepRecord] = [
        StepRecord(
            key=step.key,
            kind=step.kind,
            status=statuses.get(step.key, StepStatus.DONE),
            result=RESULT_BY_STEP_KEY.get(step.key),
            error=SLOW if step.key == stopped_at else None,
            compensation_error=SLOW if statuses.get(step.key) is StepStatus.COMPENSATION_FAILED else None,
        )
        for step in kind.plan(trace_id="t", prepared=PREPARED).steps
    ]
    return SagaRecord(saga_id="t", status=status, steps=steps, stopped_at=stopped_at)


def test_an_added_user_without_a_password_is_refused_at_once(kind: SingleSitePermissionsUpdate) -> None:
    with pytest.raises(expected_exception=InvalidRequestValueError):
        kind.prepare(
            request=UpdateDatabasePermissionsRequest(
                target=UpdateDatabaseTarget(cluster=CLUSTER.fqdn),
                database=TREE,
                users=[DesiredUser(name="new", acl_rule="+@read ~orders:*")],
            )
        )


def test_under_the_lock_the_whole_tree_is_checked_with_the_kept_users(
    kind: SingleSitePermissionsUpdate, tree_check: MagicMock
) -> None:
    kind.check_before_start(prepared=PREPARED)

    assert tree_check.ensure_the_whole_tree.call_args.kwargs["kept_user_names"] == {"app", "keep"}


def test_under_the_lock_the_names_of_added_users_are_checked(
    kind: SingleSitePermissionsUpdate, name_availability: MagicMock
) -> None:
    kind.check_before_start(prepared=PREPARED)

    assert name_availability.ensure_free.call_args.kwargs["requested_names"] == [
        RequestedName(kind=ResourceType.ACL, name="orders-new-acl"),
        RequestedName(kind=ResourceType.ROLE, name="orders-new-role"),
        RequestedName(kind=ResourceType.USER, name="new"),
    ]


def test_a_succeeded_update_returns_a_password_only_where_it_set_one(
    kind: SingleSitePermissionsUpdate,
) -> None:
    database: DatabaseResult | object = kind.succeeded_operation(
        trace_id="t",
        prepared=PREPARED,
        record=record(kind=kind, status=SagaStatus.SUCCEEDED, stopped_at=None, statuses={}),
    ).database

    assert isinstance(database, DatabaseResult) and [
        (permission.user_name, permission.user_password) for permission in database.cluster.db.permissions
    ] == [("app", APP_PASSWORD), ("keep", None), ("new", NEW_PASSWORD)]


IRREVERSIBLE_STOP: dict[str, StepStatus] = {
    "password/app": StepStatus.FAILED,
    "delete-user/old": StepStatus.PENDING,
    "delete-role/old": StepStatus.PENDING,
    "delete-acl/old": StepStatus.PENDING,
}


def test_a_stop_in_the_irreversible_part_lists_what_was_not_done(kind: SingleSitePermissionsUpdate) -> None:
    remaining = kind.remaining_resources(
        prepared=PREPARED,
        record=record(
            kind=kind,
            status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
            stopped_at="password/app",
            statuses=IRREVERSIBLE_STOP,
        ),
        errors=ErrorSettings.load(),
    )

    assert [(item.resource_type, item.uid) for item in remaining] == [
        (ResourceType.USER, 12),
        (ResourceType.USER, 14),
        (ResourceType.ROLE, 6),
        (ResourceType.ACL, 11),
    ]


def test_a_stop_in_the_irreversible_part_returns_the_database_read_before_it(
    kind: SingleSitePermissionsUpdate,
) -> None:
    database: DatabaseResult | None = kind.database_after_failure(
        prepared=PREPARED,
        record=record(
            kind=kind,
            status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
            stopped_at="password/app",
            statuses=IRREVERSIBLE_STOP,
        ),
    )

    assert database is not None and [
        permission.user_password for permission in database.cluster.db.permissions
    ] == [None, None, NEW_PASSWORD]


def test_a_failed_undo_lists_only_the_objects_it_left_changed(kind: SingleSitePermissionsUpdate) -> None:
    undone: dict[str, StepStatus] = {
        step.key: StepStatus.COMPENSATED for step in kind.plan(trace_id="t", prepared=PREPARED).steps
    }
    remaining = kind.remaining_resources(
        prepared=PREPARED,
        record=record(
            kind=kind,
            status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
            stopped_at="read-permissions",
            statuses={
                **undone,
                "update-acl/app": StepStatus.COMPENSATION_FAILED,
                "update-acl/keep": StepStatus.COMPENSATION_FAILED,
                "read-permissions": StepStatus.FAILED,
                "password/app": StepStatus.PENDING,
            },
        ),
        errors=ErrorSettings.load(),
    )

    assert [(item.resource_type, item.uid) for item in remaining] == [(ResourceType.ACL, 9)]


@pytest.fixture
def stop_with_a_failed_undo(kind: SingleSitePermissionsUpdate) -> SagaRecord:
    undone: dict[str, StepStatus] = {
        step.key: StepStatus.COMPENSATED for step in kind.plan(trace_id="t", prepared=PREPARED).steps
    }
    return record(
        kind=kind,
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        stopped_at="password/app",
        statuses={
            **undone,
            "password/app": StepStatus.FAILED,
            "role/new": StepStatus.COMPENSATION_FAILED,
            "delete-user/old": StepStatus.PENDING,
            "delete-role/old": StepStatus.PENDING,
            "delete-acl/old": StepStatus.PENDING,
        },
    )


def test_a_first_password_failure_with_a_failed_undo_returns_no_database(
    kind: SingleSitePermissionsUpdate, stop_with_a_failed_undo: SagaRecord
) -> None:
    assert kind.database_after_failure(prepared=PREPARED, record=stop_with_a_failed_undo) is None


def test_a_first_password_failure_with_a_failed_undo_lists_what_was_not_undone(
    kind: SingleSitePermissionsUpdate, stop_with_a_failed_undo: SagaRecord
) -> None:
    remaining = kind.remaining_resources(
        prepared=PREPARED, record=stop_with_a_failed_undo, errors=ErrorSettings.load()
    )

    assert [(item.resource_type, item.uid) for item in remaining] == [(ResourceType.ROLE, 22)]
