from uuid import UUID

from pydantic import BaseModel
from tests.unit.planning.site_change.site_change_fixtures import (
    active_active_steps,
    cluster,
    creation_steps,
    permissions_steps,
    step,
)

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.site_change.site_addition import SiteAddition
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.held_permission import WantedPermission
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import (
    UpdateCrdbInstancesInput,
)
from redis_enterprise_services.steps.permissions.read_permissions import (
    ReadPermissionsInput,
)
from redis_enterprise_services.steps.read_database import ReadDatabaseInput

GUID: str = "d71cefce-4e31-41fd-b654-37cbb2f39a01"
NEW: str = "cluster-c.net-a"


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


def planner() -> SiteAdditionPlanner:
    return SiteAdditionPlanner(
        resource_naming=UserResourceNaming(settings=UserResourcesSettings.load()),
        add_instance=step(step_type=AddCrdbInstanceStep),
        creation_steps=creation_steps(),
        active_active_steps=active_active_steps(),
        permissions_steps=permissions_steps(),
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
