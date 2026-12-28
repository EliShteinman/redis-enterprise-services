from unittest.mock import MagicMock, create_autospec
from uuid import UUID

from pydantic import BaseModel, SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.site_change.site_addition import SiteAddition
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceStep
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import (
    UpdateCrdbInstancesInput,
    UpdateCrdbInstancesStep,
)
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import (
    ReadPermissionsInput,
    ReadPermissionsStep,
)
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseInput, ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
NEW: str = "cluster-c.net-a"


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
        SiteTree(cluster="cluster-b.net-a", instance_id=2, db_uid=5, permissions=[]),
    ],
)
SITES: Sites = Sites.of_crdb(clusters=[cluster(name="a"), cluster(name="b")])
NEW_SITE: Site = Site.of_crdb(cluster=cluster(name="c"))
USERS: list[DatabaseUserSpec] = [
    DatabaseUserSpec(name="app", acl_rule="+@all ~orders:*", password="N3w-Passw0rd")
]


def step(*, step_type: type) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=StepKind.COMPENSATABLE)


def planner() -> SiteAdditionPlanner:
    return SiteAdditionPlanner(
        resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
        add_instance=step(step_type=AddCrdbInstanceStep),
        creation_steps=CreationSteps(
            create_database=step(step_type=CreateResourceStep),
            create_acl=step(step_type=CreateResourceStep),
            create_role=step(step_type=CreateResourceStep),
            create_user=step(step_type=CreateResourceStep),
            update_database=step(step_type=UpdateDatabaseStep),
            read_database=step(step_type=ReadDatabaseStep),
            role_management=UserResourcesSettings.load().role_management,
        ),
        active_active_steps=ActiveActiveSteps(
            create_crdb=step(step_type=CreateCrdbStep),
            find_local_instance=step(step_type=FindLocalCrdbInstanceStep),
            update_instances=step(step_type=UpdateCrdbInstancesStep),
            read_crdb=step(step_type=ReadCrdbStep),
            database_body_builder=MagicMock(),
        ),
        permissions_steps=PermissionsSteps(
            update_acl=step(step_type=UpdateAclStep),
            read_permissions=step(step_type=ReadPermissionsStep),
            set_password=step(step_type=SetUserPasswordStep),
        ),
    )


def plan() -> SagaPlan:
    return planner().plan(
        saga_id="t", addition=SiteAddition(sites=SITES, new_site=NEW_SITE, tree=TREE, users=USERS)
    )


def input_of[TInput: BaseModel](*, key: str, input_type: type[TInput]) -> TInput:
    results: StepResults = StepResults()
    results.keep(key=f"{NEW}/local-database", result=LocalCrdbInstance(instance_id=3, db_uid=8))
    for created_key, uid in {f"{NEW}/acl/app": 31, f"{NEW}/role/app": 32, f"{NEW}/user/app": 33}.items():
        results.keep(
            key=created_key,
            result=CreatedResource(
                uid=uid, name=created_key, action_uid=None, fields=NamedResource(uid=uid, name=created_key)
            ),
        )
    return input_type.model_validate(
        obj=next(planned for planned in plan().steps if planned.key == key)
        .prepare(step_results=results)
        .step_input
    )


def test_the_steps_run_in_addition_order() -> None:
    assert [planned.key for planned in plan().steps] == [
        "add-instance",
        f"{NEW}/local-database",
        f"{NEW}/acl/app",
        f"{NEW}/role/app",
        f"{NEW}/user/app",
        "permissions",
        "cluster-a.net-a/read-database",
        "cluster-a.net-a/read-permissions",
        "cluster-b.net-a/read-database",
        "cluster-b.net-a/read-permissions",
        f"{NEW}/read-database",
        f"{NEW}/read-permissions",
        "read-crdb",
    ]


def test_the_role_permissions_go_only_to_the_new_instance() -> None:
    assert input_of(key="permissions", input_type=UpdateCrdbInstancesInput).values_by_instance == {
        3: DatabaseFields(roles_permissions=[RolePermission(role_uid=32, redis_acl_uid=31)])
    }


def test_an_existing_site_is_read_for_its_pairs() -> None:
    assert input_of(
        key="cluster-a.net-a/read-database", input_type=ReadDatabaseInput
    ).expected_values == DatabaseFields(roles_permissions=[RolePermission(role_uid=4, redis_acl_uid=9)])


def test_an_existing_site_is_read_without_expecting_a_rule() -> None:
    assert input_of(key="cluster-a.net-a/read-permissions", input_type=ReadPermissionsInput).wanted == [
        WantedPermission(user_uid=12, role_uid=4, acl_uid=9, acl_rule=None)
    ]


def test_the_lock_covers_the_new_cluster_too() -> None:
    assert plan().lock_keys[-2:] == [
        "https://cluster-c.net-a:9443/database/orders",
        "https://cluster-c.net-a:9443/user/app",
    ]
