from unittest.mock import create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.deletion.requests.delete_database_request import (
    DeleteDatabaseRequest,
    DeleteDatabaseTarget,
)
from redis_enterprise_services.deletion.single_site_deletion import PreparedDeletion, SingleSiteDeletion
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.planning import NoMatchingClusterError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep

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
TREE: DatabaseTree = DatabaseTree(
    db_uid=7,
    name="orders",
    permissions=[UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)],
)
PREPARED: PreparedDeletion = PreparedDeletion(cluster=CLUSTER, tree=TREE)


@pytest.fixture
def kind() -> SingleSiteDeletion:
    return SingleSiteDeletion(
        clusters=[CLUSTER],
        target_resolver=ClusterTargetResolver(credentials_by_api_url={CLUSTER.api_url: CLUSTER.credentials}),
        tree_check=create_autospec(spec=DatabaseTreeCheck, instance=True),
        planner=SingleSiteDeletionPlanner(
            delete_database=create_autospec(spec=DeleteDatabaseStep, instance=True, kind=StepKind.PIVOT),
            delete_user=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
            delete_role=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
            delete_acl=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
            resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
            lock_key_templates=LockKeyTemplates(),
        ),
    )


def test_the_database_is_deleted_first_then_each_user_its_role_and_its_acl(kind: SingleSiteDeletion) -> None:
    plan: SagaPlan = kind.plan(trace_id="t", prepared=PREPARED)

    assert [(step.key, step.kind) for step in plan.steps] == [
        ("delete-database", StepKind.PIVOT),
        ("delete-user/app", StepKind.RETRIABLE),
        ("delete-role/app", StepKind.RETRIABLE),
        ("delete-acl/app", StepKind.RETRIABLE),
    ]


def test_the_delete_locks_the_names_the_creation_locked(kind: SingleSiteDeletion) -> None:
    assert kind.plan(trace_id="t", prepared=PREPARED).lock_keys == [
        "https://cluster-a.net-a:9443/database/orders",
        "https://cluster-a.net-a:9443/user/app",
    ]


def test_a_cluster_that_is_not_configured_is_refused_at_once(kind: SingleSiteDeletion) -> None:
    with pytest.raises(expected_exception=NoMatchingClusterError):
        kind.prepare(
            request=DeleteDatabaseRequest(
                target=DeleteDatabaseTarget(cluster="cluster-z.net-a"), database=TREE
            )
        )


def record(*, status: SagaStatus, step_status: StepStatus, already_gone: bool = False) -> SagaRecord:
    steps: list[StepRecord] = [
        StepRecord(
            key=key,
            kind=StepKind.RETRIABLE,
            status=step_status if key != "delete-database" else StepStatus.DONE,
            result={"uid": uid, "name": name, "already_gone": already_gone}
            if step_status is StepStatus.DONE or key == "delete-database"
            else None,
            error=None
            if step_status is StepStatus.DONE
            else StepError(code="cluster_action_timeout", message="slow"),
        )
        for key, uid, name in (
            ("delete-database", 7, "orders"),
            ("delete-user/app", 12, "app"),
            ("delete-role/app", 4, "orders-app-role"),
            ("delete-acl/app", 9, "orders-app-acl"),
        )
    ]
    return SagaRecord(saga_id="t", status=status, steps=steps)


def test_a_succeeded_delete_lists_every_object_and_whether_it_was_already_gone(
    kind: SingleSiteDeletion,
) -> None:
    operation: Operation = kind.succeeded_operation(
        trace_id="t",
        prepared=PREPARED,
        record=record(status=SagaStatus.SUCCEEDED, step_status=StepStatus.DONE, already_gone=True),
    )

    assert [(item.resource_type, item.uid, item.already_gone) for item in operation.deleted or []] == [
        (ResourceType.DATABASE, 7, True),
        (ResourceType.USER, 12, True),
        (ResourceType.ROLE, 4, True),
        (ResourceType.ACL, 9, True),
    ]


def test_a_stopped_delete_reports_what_is_still_on_the_cluster(kind: SingleSiteDeletion) -> None:
    remaining: list[RemainingResource] = kind.remaining_resources(
        prepared=PREPARED,
        record=record(status=SagaStatus.REQUIRES_MANUAL_INTERVENTION, step_status=StepStatus.FAILED),
        errors=ErrorSettings.load(),
    )

    assert [(item.resource_type, item.uid, item.last_error) for item in remaining] == [
        (ResourceType.USER, 12, "cluster_timeout: slow"),
        (ResourceType.ROLE, 4, "cluster_timeout: slow"),
        (ResourceType.ACL, 9, "cluster_timeout: slow"),
    ]
