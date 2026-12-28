from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.permissions.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.plan.saga_plan import AnyPlannedStep, SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep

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
    permissions=[
        UserTree(user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9),
        UserTree(user_uid=13, user_name="old", role_uid=5, role_name="orders-old-role", acl_uid=10),
    ],
)


def compensatable(step_type: type) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=StepKind.COMPENSATABLE)


def retriable(step_type: type) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=StepKind.RETRIABLE)


@pytest.fixture
def planner() -> SingleSitePermissionsPlanner:
    naming: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())
    return SingleSitePermissionsPlanner(
        resource_naming=naming,
        creation_steps=CreationSteps(
            create_database=compensatable(CreateResourceStep),
            create_acl=compensatable(CreateResourceStep),
            create_role=compensatable(CreateResourceStep),
            create_user=compensatable(CreateResourceStep),
            update_database=compensatable(UpdateDatabaseStep),
            read_database=compensatable(ReadDatabaseStep),
            role_management=UserResourcesSettings.load().role_management,
        ),
        permissions_steps=PermissionsSteps(
            update_acl=compensatable(UpdateAclStep),
            read_permissions=compensatable(ReadPermissionsStep),
            set_password=retriable(SetUserPasswordStep),
        ),
        deletion_planner=SingleSiteDeletionPlanner(
            delete_database=create_autospec(spec=DeleteDatabaseStep, instance=True, kind=StepKind.PIVOT),
            delete_user=retriable(DeleteResourceStep),
            delete_role=retriable(DeleteResourceStep),
            delete_acl=retriable(DeleteResourceStep),
            resource_naming=naming,
        ),
    )


ADD_CHANGE_PASSWORD_REMOVE: list[DesiredUser] = [
    DesiredUser(name="app", acl_rule="+@all ~orders:*", password="N3w-Passw0rd"),
    DesiredUser(name="new", acl_rule="+@read ~orders:*", password="Fr3sh-Passw0rd"),
]


def test_the_steps_create_then_change_rules_then_role_permissions_then_read_then_set_passwords_then_remove(
    planner: SingleSitePermissionsPlanner,
) -> None:
    plan: SagaPlan = planner.plan(
        site=Site.alone(cluster=CLUSTER), tree=TREE, users=ADD_CHANGE_PASSWORD_REMOVE
    )

    assert [(step.key, step.kind) for step in plan.steps] == [
        ("acl/new", StepKind.COMPENSATABLE),
        ("role/new", StepKind.COMPENSATABLE),
        ("user/new", StepKind.COMPENSATABLE),
        ("update-acl/app", StepKind.COMPENSATABLE),
        ("permissions", StepKind.COMPENSATABLE),
        ("read-database", StepKind.COMPENSATABLE),
        ("read-permissions", StepKind.COMPENSATABLE),
        ("password/app", StepKind.RETRIABLE),
        ("delete-user/old", StepKind.RETRIABLE),
        ("delete-role/old", StepKind.RETRIABLE),
        ("delete-acl/old", StepKind.RETRIABLE),
    ]


def test_the_role_permissions_are_not_sent_when_no_user_is_added_or_removed(
    planner: SingleSitePermissionsPlanner,
) -> None:
    plan: SagaPlan = planner.plan(
        site=Site.alone(cluster=CLUSTER),
        tree=TREE,
        users=[
            DesiredUser(name="app", acl_rule="+@read ~orders:*"),
            DesiredUser(name="old", acl_rule="+@read ~orders:*"),
        ],
    )

    assert "permissions" not in [step.key for step in plan.steps]


def test_removing_every_user_reads_back_empty_role_permissions(planner: SingleSitePermissionsPlanner) -> None:
    plan: SagaPlan = planner.plan(site=Site.alone(cluster=CLUSTER), tree=TREE, users=[])
    read_database: AnyPlannedStep = next(step for step in plan.steps if step.key == "read-database")

    assert read_database.build_input(step_results=StepResults()).expected_values == DatabaseFields(
        roles_permissions=[]
    )


def test_the_lock_holds_the_database_and_every_user_name_held_or_added(
    planner: SingleSitePermissionsPlanner,
) -> None:
    assert planner.plan(
        site=Site.alone(cluster=CLUSTER), tree=TREE, users=ADD_CHANGE_PASSWORD_REMOVE
    ).lock_keys == [
        "https://cluster-a.net-a:9443/database/orders",
        "https://cluster-a.net-a:9443/user/app",
        "https://cluster-a.net-a:9443/user/old",
        "https://cluster-a.net-a:9443/user/new",
    ]
