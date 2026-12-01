from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from pydantic import SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.service.state_settings import LockKeyTemplates
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
    PlacedSite,
)
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import (
    UpdateCrdbInstancesInput,
    UpdateCrdbInstancesStep,
)
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"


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


APP_ON_A: UserTree = UserTree(
    user_uid=12, user_name="app", role_uid=4, role_name="orders-app-role", acl_uid=9
)
OLD_ON_A: UserTree = UserTree(
    user_uid=13, user_name="old", role_uid=5, role_name="orders-old-role", acl_uid=10
)
APP_ON_B: UserTree = UserTree(
    user_uid=22, user_name="app", role_uid=6, role_name="orders-app-role", acl_uid=7
)
SITE_A: SiteTree = SiteTree(
    cluster="cluster-a.net-a", instance_id=1, db_uid=3, permissions=[APP_ON_A, OLD_ON_A]
)
SITE_B: SiteTree = SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5, permissions=[APP_ON_B])
TREE: CrdbTree = CrdbTree(crdb_guid=UUID(GUID), name="orders", sites=[SITE_A, SITE_B])
SITES: list[PlacedSite] = [(cluster(name="a"), SITE_A), (cluster(name="b"), SITE_B)]


def step(*, step_type: type, kind: StepKind = StepKind.COMPENSATABLE) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=kind)


@pytest.fixture
def planner() -> ActiveActivePermissionsPlanner:
    naming: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())
    retriable: StepKind = StepKind.RETRIABLE
    permissions_steps: PermissionsSteps = PermissionsSteps(
        update_acl=step(step_type=UpdateAclStep),
        read_permissions=step(step_type=ReadPermissionsStep),
        set_password=step(step_type=SetUserPasswordStep, kind=retriable),
        roles_permissions_field="roles_permissions",
    )
    return ActiveActivePermissionsPlanner(
        site_planner=SingleSitePermissionsPlanner(
            resource_naming=naming,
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
                resource_naming=naming,
                lock_key_templates=LockKeyTemplates(),
            ),
            lock_key_templates=LockKeyTemplates(),
        ),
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
    )


def test_every_site_gets_its_own_steps_and_one_crdb_update_sends_the_pairs(
    planner: ActiveActivePermissionsPlanner,
) -> None:
    plan: SagaPlan = planner.plan(
        saga_id="t",
        sites=SITES,
        tree=TREE,
        users=[
            DesiredUser(name="app", acl_rule="+@all ~orders:*", password="N3w-Passw0rd"),
            DesiredUser(name="new", acl_rule="+@read ~orders:*", password="Fr3sh-Passw0rd"),
        ],
    )

    assert [step.key for step in plan.steps] == [
        "cluster-a.net-a/acl/new",
        "cluster-a.net-a/role/new",
        "cluster-a.net-a/user/new",
        "cluster-b.net-a/acl/new",
        "cluster-b.net-a/role/new",
        "cluster-b.net-a/user/new",
        "cluster-a.net-a/update-acl/app",
        "cluster-b.net-a/update-acl/app",
        "permissions",
        "cluster-a.net-a/read-database",
        "cluster-a.net-a/read-permissions",
        "cluster-b.net-a/read-database",
        "cluster-b.net-a/read-permissions",
        "read-crdb",
        "cluster-a.net-a/password/app",
        "cluster-b.net-a/password/app",
        "cluster-a.net-a/delete-user/old",
        "cluster-a.net-a/delete-role/old",
        "cluster-a.net-a/delete-acl/old",
    ]


def test_the_crdb_update_names_only_the_sites_whose_pairs_change(
    planner: ActiveActivePermissionsPlanner,
) -> None:
    plan: SagaPlan = planner.plan(
        saga_id="t", sites=SITES, tree=TREE, users=[DesiredUser(name="app", acl_rule="+@all ~orders:*")]
    )
    permissions_input: UpdateCrdbInstancesInput = next(
        planned for planned in plan.steps if planned.key == "permissions"
    ).build_input(step_results=StepResults())

    assert (permissions_input.guid, permissions_input.values_by_instance) == (
        GUID,
        {1: {"roles_permissions": [{"role_uid": 4, "redis_acl_uid": 9}]}},
    )
