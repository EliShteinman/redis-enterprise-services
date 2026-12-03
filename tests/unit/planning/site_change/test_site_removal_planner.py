from uuid import UUID

from tests.unit.planning.site_change.site_change_fixtures import (
    active_active_steps,
    cluster,
    creation_steps,
    permissions_steps,
    step,
)

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.site import PlacedSite, Sites
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemovalPlanner
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree, UserTree
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.remove_crdb_instance import (
    RemoveCrdbInstanceInput,
    RemoveCrdbInstanceStep,
)
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep

TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID("d71cefce-4e31-41fd-b654-37cbb2f39a01"),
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
PLACED: list[PlacedSite] = Sites.of_crdb(clusters=[cluster(name="a"), cluster(name="b")]).placed(
    trees=TREE.sites
)


def plan_removing_the_first_site() -> SagaPlan:
    naming: UserResourceNaming = UserResourceNaming(settings=UserResourcesSettings.load())
    planner: SiteRemovalPlanner = SiteRemovalPlanner(
        remove_instance=step(step_type=RemoveCrdbInstanceStep),
        creation_steps=creation_steps(),
        active_active_steps=active_active_steps(),
        permissions_steps=permissions_steps(),
        deletion_planner=SingleSiteDeletionPlanner(
            delete_database=step(step_type=DeleteDatabaseStep),
            delete_user=step(step_type=DeleteResourceStep),
            delete_role=step(step_type=DeleteResourceStep),
            delete_acl=step(step_type=DeleteResourceStep),
            resource_naming=naming,
        ),
    )
    return planner.plan(saga_id="t", remaining=PLACED[1:], leaving=PLACED[0], tree=TREE)


def test_the_remaining_sites_are_read_before_the_instance_leaves_and_its_users_are_deleted() -> None:
    assert [planned.key for planned in plan_removing_the_first_site().steps] == [
        "cluster-b.net-a/read-database",
        "cluster-b.net-a/read-permissions",
        "read-crdb",
        "remove-instance",
        "cluster-a.net-a/delete-user/app",
        "cluster-a.net-a/delete-role/app",
        "cluster-a.net-a/delete-acl/app",
    ]


def test_the_removal_is_sent_to_the_first_remaining_site_for_the_leaving_instance() -> None:
    removal: RemoveCrdbInstanceInput = RemoveCrdbInstanceInput.model_validate(
        obj=next(
            planned for planned in plan_removing_the_first_site().steps if planned.key == "remove-instance"
        )
        .prepare(step_results=StepResults())
        .step_input
    )

    assert (removal.coordinator.api_url, removal.instance_id, removal.local_database.db_uid) == (
        "https://cluster-b.net-a:9443",
        1,
        3,
    )
