from unittest.mock import MagicMock, create_autospec
from uuid import UUID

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
from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.planning import (
    DuplicateSitesError,
    InvalidRequestValueError,
    NameTakenError,
)
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    RequestedName,
    TakenName,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
)
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesStep
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActivePermissionsUpdate,
    PreparedCrdbPermissionsUpdate,
)
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
NAMING: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())


def cluster(*, name: str) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=f"cluster-{name}.net-a",
        network="net-a",
        environment=Environment.PROD,
        site=name,
        type=ClusterType.GENERIC,
        api_url=f"https://cluster-{name}.net-a:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
    )


CLUSTER_A: ConfiguredCluster = cluster(name="a")
CLUSTER_B: ConfiguredCluster = cluster(name="b")
APP_ON_A: UserTree = UserTree(
    user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9
)
APP_ON_B: UserTree = UserTree(
    user_uid=22, user_name="app", role_uid=6, role_name="orders-app-role", acl_uid=7
)
TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID(GUID),
    name="orders",
    sites=[
        SiteTree(cluster=CLUSTER_A.fqdn, instance_id=1, db_uid=3, permissions=[APP_ON_A]),
        SiteTree(cluster=CLUSTER_B.fqdn, instance_id=2, db_uid=5, permissions=[APP_ON_B]),
    ],
)
PASSWORD: str = "N3w-Passw0rd"
USERS: list[DesiredUser] = [DesiredUser(name="app", acl_rule="+@all ~orders:*", password=PASSWORD)]
PREPARED: PreparedCrdbPermissionsUpdate = PreparedCrdbPermissionsUpdate(
    clusters=[CLUSTER_A, CLUSTER_B], tree=TREE, users=USERS
)
PREPARED_WITH_A_NEW_USER: PreparedCrdbPermissionsUpdate = PreparedCrdbPermissionsUpdate(
    clusters=[CLUSTER_A, CLUSTER_B],
    tree=TREE,
    users=[*USERS, DesiredUser(name="new", acl_rule="+@read ~orders:*", password="Fr3sh-Passw0rd")],
)


def step(*, step_type: type, kind: StepKind = StepKind.COMPENSATABLE) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=kind)


@pytest.fixture
def tree_check() -> MagicMock:
    return create_autospec(spec=CrdbTreeCheck, instance=True)


@pytest.fixture
def name_availability() -> MagicMock:
    return create_autospec(spec=NameAvailability, instance=True)


@pytest.fixture
def kind(tree_check: MagicMock, name_availability: MagicMock) -> ActiveActivePermissionsUpdate:
    retriable: StepKind = StepKind.RETRIABLE
    permissions_steps: PermissionsSteps = PermissionsSteps(
        update_acl=step(step_type=UpdateAclStep),
        read_permissions=step(step_type=ReadPermissionsStep),
        set_password=step(step_type=SetUserPasswordStep, kind=retriable),
        roles_permissions_field="roles_permissions",
    )
    site_planner: SingleSitePermissionsPlanner = SingleSitePermissionsPlanner(
        resource_naming=NAMING,
        creation_steps=CreationSteps(
            create_database=step(step_type=CreateResourceStep),
            create_acl=step(step_type=CreateResourceStep),
            create_role=step(step_type=CreateResourceStep),
            create_user=step(step_type=CreateResourceStep),
            update_database=step(step_type=UpdateDatabaseStep),
            read_database=step(step_type=ReadDatabaseStep),
            role_management=UserResourcesSettings.load().role_management,
            roles_permissions_field="roles_permissions",
        ),
        permissions_steps=permissions_steps,
        deletion_planner=SingleSiteDeletionPlanner(
            delete_database=step(step_type=DeleteDatabaseStep, kind=StepKind.PIVOT),
            delete_user=step(step_type=DeleteResourceStep, kind=retriable),
            delete_role=step(step_type=DeleteResourceStep, kind=retriable),
            delete_acl=step(step_type=DeleteResourceStep, kind=retriable),
            resource_naming=NAMING,
            lock_key_templates=LockKeyTemplates(),
        ),
        lock_key_templates=LockKeyTemplates(),
    )
    return ActiveActivePermissionsUpdate(
        clusters=[CLUSTER_A, CLUSTER_B],
        target_resolver=ClusterTargetResolver(
            credentials_by_api_url={c.api_url: c.credentials for c in (CLUSTER_A, CLUSTER_B)}
        ),
        users_rules=DesiredUsersRules(
            resource_naming=NAMING,
            redis_names=RedisNamesSettings.load(),
            redis_rules=RedisRulesSettings.load(),
        ),
        tree_check=tree_check,
        name_availability=name_availability,
        resource_naming=NAMING,
        site_planner=site_planner,
        planner=ActiveActivePermissionsPlanner(
            site_planner=site_planner,
            permissions_steps=permissions_steps,
            active_active_steps=ActiveActiveSteps(
                create_crdb=step(step_type=CreateCrdbStep),
                find_local_instance=step(step_type=FindLocalCrdbInstanceStep),
                update_instances=step(step_type=UpdateCrdbInstancesStep),
                read_crdb=step(step_type=ReadCrdbStep),
                database_body_builder=MagicMock(),
                database_secret_fields=frozenset(),
                roles_permissions_field="roles_permissions",
            ),
            lock_key_templates=LockKeyTemplates(),
        ),
        fields=ClusterApiSettings.load().fields,
        endpoints_field=DatabaseSettings.load().endpoints_field,
    )


def read_back(*, uid: int, fqdn: str) -> JsonValue:
    return {
        "values": {
            **NewDatabase(name="orders", memory_size=104857600).model_dump(mode="json"),
            "uid": uid,
            "endpoints": [{"dns_name": f"redis-12000.{fqdn}", "port": 12000, "addr": ["10.0.0.1"]}],
        },
        "cluster_state_id": 1,
    }


def permissions_read(*, user: UserTree) -> JsonValue:
    return {
        "permissions": [
            {
                **user.model_dump(exclude={"role_name"}),
                "role_name": user.role_name,
                "acl_rule": "+@all ~orders:*",
            }
        ]
    }


RESULT_BY_STEP_KEY: dict[str, JsonValue] = {
    "cluster-a.net-a/update-acl/app": {"uid": 9, "name": "orders-app-acl", "old_rule": "+@all ~orders:*"},
    "cluster-b.net-a/update-acl/app": {"uid": 7, "name": "orders-app-acl", "old_rule": "+@all ~orders:*"},
    "cluster-a.net-a/read-database": read_back(uid=3, fqdn=CLUSTER_A.fqdn),
    "cluster-b.net-a/read-database": read_back(uid=5, fqdn=CLUSTER_B.fqdn),
    "cluster-a.net-a/read-permissions": permissions_read(user=APP_ON_A),
    "cluster-b.net-a/read-permissions": permissions_read(user=APP_ON_B),
    "read-crdb": {
        "default_db_config": {"name": "orders"},
        "causal_consistency": False,
        "encryption": False,
        "instances": [
            {"cluster_url": CLUSTER_A.api_url, "id": 1, "compression": 3},
            {"cluster_url": CLUSTER_B.api_url, "id": 2, "compression": 3},
        ],
    },
    "cluster-a.net-a/password/app": {"uid": 12, "name": "app"},
    "cluster-b.net-a/password/app": {"uid": 22, "name": "app"},
    "cluster-a.net-a/role/new": {"uid": 31, "name": "orders-new-role", "fields": {}, "action_uid": None},
}


def record(
    *, kind: ActiveActivePermissionsUpdate, status: SagaStatus, stopped_at: str | None = None
) -> SagaRecord:
    return SagaRecord(
        saga_id="t",
        status=status,
        steps=[
            StepRecord(
                key=planned.key,
                kind=planned.kind,
                status=StepStatus.FAILED if planned.key == stopped_at else StepStatus.DONE,
                result=None if planned.key == stopped_at else RESULT_BY_STEP_KEY.get(planned.key),
                error=StepError(code="cluster_rejected_request", message="refused")
                if planned.key == stopped_at
                else None,
            )
            for planned in kind.plan(trace_id="t", prepared=PREPARED).steps
        ],
        stopped_at=stopped_at,
    )


def test_a_user_missing_on_one_site_needs_a_password(kind: ActiveActivePermissionsUpdate) -> None:
    tree_with_app_only_on_a: CrdbTree = TREE.model_copy(
        update={"sites": [TREE.sites[0], TREE.sites[1].model_copy(update={"permissions": []})]}
    )

    with pytest.raises(expected_exception=InvalidRequestValueError):
        kind.prepare(
            request=UpdateCrdbPermissionsRequest(
                crdb=tree_with_app_only_on_a, users=[DesiredUser(name="app", acl_rule="+@all ~orders:*")]
            )
        )


def test_two_sites_on_one_cluster_are_refused_at_once(kind: ActiveActivePermissionsUpdate) -> None:
    with pytest.raises(expected_exception=DuplicateSitesError):
        kind.prepare(
            request=UpdateCrdbPermissionsRequest(
                crdb=TREE.model_copy(update={"sites": [TREE.sites[0], TREE.sites[0]]}), users=USERS
            )
        )


def test_a_succeeded_update_returns_each_site_with_its_own_permissions(
    kind: ActiveActivePermissionsUpdate,
) -> None:
    database: object = kind.succeeded_operation(
        trace_id="t", prepared=PREPARED, record=record(kind=kind, status=SagaStatus.SUCCEEDED)
    ).database

    assert isinstance(database, ActiveActiveDatabaseResult) and [
        (site.cluster, site.instance_id, [(p.user_uid, p.user_password) for p in site.db.permissions])
        for site in database.clusters
    ] == [
        (CLUSTER_A.fqdn, 1, [(12, PASSWORD)]),
        (CLUSTER_B.fqdn, 2, [(22, PASSWORD)]),
    ]


def test_a_password_not_set_on_one_site_is_reported_on_that_site(kind: ActiveActivePermissionsUpdate) -> None:
    stopped: SagaRecord = record(
        kind=kind,
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        stopped_at="cluster-b.net-a/password/app",
    )

    assert [
        (item.cluster_url, item.resource_type, item.uid)
        for item in kind.remaining_resources(prepared=PREPARED, record=stopped, errors=ErrorSettings.load())
    ] == [(CLUSTER_B.api_url, "user", 22)]


def test_under_the_lock_the_whole_tree_is_checked_with_the_kept_users(
    kind: ActiveActivePermissionsUpdate, tree_check: MagicMock
) -> None:
    kind.check_before_start(prepared=PREPARED_WITH_A_NEW_USER)

    assert tree_check.ensure_the_whole_tree.call_args.kwargs["kept_user_names"] == {"app"}


def new_user_taken_on_every_cluster(
    *, clusters: list[ConfiguredCluster], requested_names: list[RequestedName]
) -> list[TakenName]:
    return [
        TakenName(kind=requested.kind, name=requested.name, cluster_fqdn=cluster.fqdn)
        for cluster in clusters
        for requested in requested_names
        if requested.name == "new"
    ]


def test_a_name_taken_on_two_sites_is_reported_for_both(
    kind: ActiveActivePermissionsUpdate, name_availability: MagicMock
) -> None:
    name_availability.find_taken_names.side_effect = new_user_taken_on_every_cluster

    with pytest.raises(expected_exception=NameTakenError) as refused:
        kind.check_before_start(prepared=PREPARED_WITH_A_NEW_USER)

    assert (
        refused.value.message == f"user new exists on {CLUSTER_A.fqdn}; user new exists on {CLUSTER_B.fqdn}"
    )


@pytest.fixture
def stop_with_a_failed_undo(kind: ActiveActivePermissionsUpdate) -> SagaRecord:
    stopped_at: str = "cluster-a.net-a/password/app"
    status_by_key: dict[str, StepStatus] = {
        stopped_at: StepStatus.FAILED,
        "cluster-a.net-a/role/new": StepStatus.COMPENSATION_FAILED,
    }
    return SagaRecord(
        saga_id="t",
        status=SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        steps=[
            StepRecord(
                key=planned.key,
                kind=planned.kind,
                status=status_by_key.get(planned.key, StepStatus.COMPENSATED),
                result=RESULT_BY_STEP_KEY.get(planned.key),
            )
            for planned in kind.plan(trace_id="t", prepared=PREPARED_WITH_A_NEW_USER).steps
        ],
        stopped_at=stopped_at,
    )


def test_a_first_password_failure_with_a_failed_undo_returns_no_database(
    kind: ActiveActivePermissionsUpdate, stop_with_a_failed_undo: SagaRecord
) -> None:
    assert (
        kind.database_after_failure(prepared=PREPARED_WITH_A_NEW_USER, record=stop_with_a_failed_undo) is None
    )


def test_a_first_password_failure_with_a_failed_undo_lists_what_was_not_undone(
    kind: ActiveActivePermissionsUpdate, stop_with_a_failed_undo: SagaRecord
) -> None:
    assert [
        (item.cluster_url, item.resource_type, item.uid)
        for item in kind.remaining_resources(
            prepared=PREPARED_WITH_A_NEW_USER, record=stop_with_a_failed_undo, errors=ErrorSettings.load()
        )
    ] == [(CLUSTER_A.api_url, "role", 31)]
