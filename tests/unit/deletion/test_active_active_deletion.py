from unittest.mock import create_autospec
from uuid import UUID

import pytest
from pydantic import SecretStr

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.deletion.active_active_deletion import (
    ActiveActiveDeletion,
    PreparedCrdbDeletion,
)
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.planning import DuplicateSitesError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.deletion.active_active_deletion_planner import (
    ActiveActiveDeletionPlanner,
)
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"


def configured(site: str) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=f"cluster-{site}.net-a",
        network="net-a",
        environment=Environment.PROD,
        site=site,
        type=ClusterType.GENERIC,
        api_url=f"https://cluster-{site}.net-a:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
    )


CLUSTERS: list[ConfiguredCluster] = [configured("a"), configured("b")]
TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID(GUID),
    name="orders",
    sites=[
        SiteTree(
            cluster="cluster-a.net-a",
            instance_id=1,
            db_uid=3,
            permissions=[
                UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9)
            ],
        ),
        SiteTree(
            cluster="cluster-b.net-a",
            instance_id=2,
            db_uid=5,
            permissions=[
                UserTree(user_uid=8, user_name="app", role_uid=3, role_name="orders-app-role", acl_uid=6)
            ],
        ),
    ],
)
PREPARED: PreparedCrdbDeletion = PreparedCrdbDeletion(clusters=CLUSTERS, tree=TREE)


@pytest.fixture
def kind() -> ActiveActiveDeletion:
    return ActiveActiveDeletion(
        clusters=CLUSTERS,
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={c.api_url: c.credentials for c in CLUSTERS}
        ),
        tree_check=create_autospec(spec=CrdbTreeCheck, instance=True),
        planner=ActiveActiveDeletionPlanner(
            delete_crdb=create_autospec(spec=DeleteCrdbStep, instance=True, kind=StepKind.PIVOT),
            site_planner=SingleSiteDeletionPlanner(
                delete_database=create_autospec(spec=DeleteDatabaseStep, instance=True, kind=StepKind.PIVOT),
                delete_user=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
                delete_role=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
                delete_acl=create_autospec(spec=DeleteResourceStep, instance=True, kind=StepKind.RETRIABLE),
                resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
                lock_key_templates=LockKeyTemplates(),
            ),
            lock_key_templates=LockKeyTemplates(),
        ),
    )


def test_the_crdb_is_deleted_first_then_each_site_s_users_roles_and_acls(kind: ActiveActiveDeletion) -> None:
    plan: SagaPlan = kind.plan(trace_id="t", prepared=PREPARED)

    assert [(step.key, step.kind) for step in plan.steps] == [
        ("delete-crdb", StepKind.PIVOT),
        ("cluster-a.net-a/delete-user/app", StepKind.RETRIABLE),
        ("cluster-a.net-a/delete-role/app", StepKind.RETRIABLE),
        ("cluster-a.net-a/delete-acl/app", StepKind.RETRIABLE),
        ("cluster-b.net-a/delete-user/app", StepKind.RETRIABLE),
        ("cluster-b.net-a/delete-role/app", StepKind.RETRIABLE),
        ("cluster-b.net-a/delete-acl/app", StepKind.RETRIABLE),
    ]


def test_the_delete_locks_the_names_on_every_site(kind: ActiveActiveDeletion) -> None:
    assert kind.plan(trace_id="t", prepared=PREPARED).lock_keys == [
        "https://cluster-a.net-a:9443/database/orders",
        "https://cluster-a.net-a:9443/user/app",
        "https://cluster-b.net-a:9443/database/orders",
        "https://cluster-b.net-a:9443/user/app",
    ]


def record(*, crdb_done: bool, children_done: bool) -> SagaRecord:
    children: list[tuple[str, int, str]] = [
        ("cluster-a.net-a/delete-user/app", 12, "app"),
        ("cluster-a.net-a/delete-role/app", 4, "orders-app-role"),
        ("cluster-a.net-a/delete-acl/app", 9, "orders-app-acl"),
        ("cluster-b.net-a/delete-user/app", 8, "app"),
        ("cluster-b.net-a/delete-role/app", 3, "orders-app-role"),
        ("cluster-b.net-a/delete-acl/app", 6, "orders-app-acl"),
    ]
    return SagaRecord(
        saga_id="t",
        status=SagaStatus.SUCCEEDED
        if crdb_done and children_done
        else SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[
            StepRecord(
                key="delete-crdb",
                kind=StepKind.PIVOT,
                status=StepStatus.DONE if crdb_done else StepStatus.FAILED,
                result={"guid": GUID, "name": "orders", "already_gone": False} if crdb_done else None,
            ),
            *(
                StepRecord(
                    key=key,
                    kind=StepKind.RETRIABLE,
                    status=StepStatus.DONE if children_done else StepStatus.PENDING,
                    result={"uid": uid, "name": name, "already_gone": False} if children_done else None,
                )
                for key, uid, name in children
            ),
        ],
    )


def test_a_succeeded_delete_lists_the_crdb_by_its_guid_then_each_local_database(
    kind: ActiveActiveDeletion,
) -> None:
    operation: Operation = kind.succeeded_operation(
        trace_id="t", prepared=PREPARED, record=record(crdb_done=True, children_done=True)
    )

    assert [(item.resource_type, item.uid, item.crdb_guid) for item in (operation.deleted or [])[:3]] == [
        (ResourceType.CRDB, None, UUID(GUID)),
        (ResourceType.DATABASE, 3, None),
        (ResourceType.DATABASE, 5, None),
    ]


def test_a_delete_stopped_at_the_crdb_reports_the_crdb_and_every_child(kind: ActiveActiveDeletion) -> None:
    remaining: list[RemainingResource] = kind.remaining_resources(
        prepared=PREPARED, record=record(crdb_done=False, children_done=False), errors=ErrorSettings.load()
    )

    assert [(item.resource_type, item.cluster_url) for item in remaining][:4] == [
        (ResourceType.CRDB, "https://cluster-a.net-a:9443"),
        (ResourceType.DATABASE, "https://cluster-a.net-a:9443"),
        (ResourceType.DATABASE, "https://cluster-b.net-a:9443"),
        (ResourceType.USER, "https://cluster-a.net-a:9443"),
    ]


def test_two_sites_that_name_one_cluster_are_refused_at_once(kind: ActiveActiveDeletion) -> None:
    site_a: SiteTree = TREE.sites[0]
    same_cluster_in_capitals: SiteTree = site_a.model_copy(update={"cluster": site_a.cluster.upper()})
    request: DeleteCrdbRequest = DeleteCrdbRequest(
        crdb=TREE.model_copy(update={"sites": [site_a, same_cluster_in_capitals]})
    )

    with pytest.raises(expected_exception=DuplicateSitesError):
        kind.prepare(request=request)


def remaining_after_a_deleted_crdb(kind: ActiveActiveDeletion) -> list[RemainingResource]:
    stopped: SagaRecord = record(crdb_done=False, children_done=False)
    crdb_step: StepRecord = stopped.steps[0].model_copy(
        update={
            "status": StepStatus.UNRESOLVED,
            "result": {
                "guid": GUID,
                "name": "orders",
                "already_gone": False,
                "local_databases_not_known_gone": [
                    {"cluster": {"network": "net-a", "api_url": "https://cluster-b.net-a:9443"}, "db_uid": 5}
                ],
            },
            "error": StepError(code="step_needs_manual_intervention", message="local database 5 is left"),
        }
    )
    return kind.remaining_resources(
        prepared=PREPARED,
        record=stopped.model_copy(update={"steps": [crdb_step, *stopped.steps[1:]]}),
        errors=ErrorSettings.load(),
    )


def test_a_deleted_crdb_with_a_local_database_left_reports_only_that_database(
    kind: ActiveActiveDeletion,
) -> None:
    remaining: list[RemainingResource] = remaining_after_a_deleted_crdb(kind)

    assert [(item.resource_type, item.cluster_url, item.uid) for item in remaining] == [
        (ResourceType.DATABASE, "https://cluster-b.net-a:9443", 5),
        (ResourceType.USER, "https://cluster-a.net-a:9443", 12),
        (ResourceType.ROLE, "https://cluster-a.net-a:9443", 4),
        (ResourceType.ACL, "https://cluster-a.net-a:9443", 9),
        (ResourceType.USER, "https://cluster-b.net-a:9443", 8),
        (ResourceType.ROLE, "https://cluster-b.net-a:9443", 3),
        (ResourceType.ACL, "https://cluster-b.net-a:9443", 6),
    ]


def test_a_local_database_left_by_a_deleted_crdb_carries_the_step_error(kind: ActiveActiveDeletion) -> None:
    left: RemainingResource = remaining_after_a_deleted_crdb(kind)[0]

    assert (left.last_error or "").startswith("internal_error: ")
