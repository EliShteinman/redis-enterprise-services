from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from pydantic import SecretStr

from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_update import CrdbSettingsUpdate
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.crdb.grow_crdb_shards import GrowCrdbShardsStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbAfterPivotStep, ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_settings import UpdateCrdbSettingsStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep, ReadDatabaseStep
from redis_enterprise_services.steps.set_default_user_password import SetDefaultUserPasswordStep

CLUSTERS: list[ConfiguredCluster] = [
    ConfiguredCluster(
        fqdn=fqdn,
        network="net-a",
        environment=Environment.PROD,
        site=fqdn,
        type=ClusterType.GENERIC,
        api_url=f"https://{fqdn}:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
    )
    for fqdn in ("a", "b")
]
TREE: CrdbTree = CrdbTree(
    crdb_guid=UUID("d71cefce-4e31-41fd-b654-37cbb2f39a01"),
    name="orders",
    sites=[
        SiteTree(cluster="a", instance_id=1, db_uid=3),
        SiteTree(cluster="b", instance_id=2, db_uid=5),
    ],
)


def step_of(*, step_type: type, kind: StepKind) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=kind)


@pytest.fixture
def planner() -> ActiveActiveSettingsPlanner:
    return ActiveActiveSettingsPlanner(
        update_settings=step_of(step_type=UpdateCrdbSettingsStep, kind=StepKind.COMPENSATABLE),
        set_default_user_password=step_of(step_type=SetDefaultUserPasswordStep, kind=StepKind.COMPENSATABLE),
        grow_shards=step_of(step_type=GrowCrdbShardsStep, kind=StepKind.PIVOT),
        read_database=step_of(step_type=ReadDatabaseStep, kind=StepKind.COMPENSATABLE),
        read_database_after_pivot=step_of(step_type=ReadDatabaseAfterPivotStep, kind=StepKind.RETRIABLE),
        read_crdb=step_of(step_type=ReadCrdbStep, kind=StepKind.COMPENSATABLE),
        read_crdb_after_pivot=step_of(step_type=ReadCrdbAfterPivotStep, kind=StepKind.RETRIABLE),
        permissions_steps=PermissionsSteps(
            update_acl=step_of(step_type=UpdateAclStep, kind=StepKind.COMPENSATABLE),
            read_permissions=step_of(step_type=ReadPermissionsStep, kind=StepKind.COMPENSATABLE),
            set_password=step_of(step_type=SetUserPasswordStep, kind=StepKind.RETRIABLE),
        ),
    )


READS_AFTER: list[str] = ["a/read-database", "b/read-database", "read-crdb"]
READS_BEFORE: list[str] = ["a/read-permissions", "b/read-permissions"]


@pytest.mark.parametrize(
    argnames=("settings", "keys"),
    argvalues=[
        pytest.param(
            CrdbSettings(database=DatabaseFields(shards_count=4), crdb=CrdbValues(compression=6)),
            ["settings", *READS_BEFORE, "irreversible-settings", *READS_AFTER],
            id="shards_grow_after_every_reversible_change",
        ),
        pytest.param(
            CrdbSettings(crdb=CrdbValues(compression=6)),
            ["settings", *READS_BEFORE, *READS_AFTER],
            id="only_reversible",
        ),
        pytest.param(
            CrdbSettings(database=DatabaseFields(shards_count=4)),
            [*READS_BEFORE, "irreversible-settings", *READS_AFTER],
            id="only_shards",
        ),
    ],
)
def test_shards_grow_last_and_every_site_is_read_at_the_end(
    planner: ActiveActiveSettingsPlanner, settings: CrdbSettings, keys: list[str]
) -> None:
    plan: SagaPlan = planner.plan(
        saga_id="saga",
        update=CrdbSettingsUpdate(sites=Sites.of_crdb(clusters=CLUSTERS), tree=TREE, settings=settings),
    )

    assert [step.key for step in plan.steps] == keys


def test_without_new_shards_the_whole_update_can_be_undone(planner: ActiveActiveSettingsPlanner) -> None:
    plan: SagaPlan = planner.plan(
        saga_id="saga",
        update=CrdbSettingsUpdate(
            sites=Sites.of_crdb(clusters=CLUSTERS),
            tree=TREE,
            settings=CrdbSettings(crdb=CrdbValues(compression=6)),
        ),
    )

    assert {step.kind for step in plan.steps} == {StepKind.COMPENSATABLE}


def test_a_password_change_is_also_set_on_every_site_and_can_be_undone(
    planner: ActiveActiveSettingsPlanner,
) -> None:
    password: DatabaseFields = DatabaseFields(authentication_redis_pass="new-password")
    plan: SagaPlan = planner.plan(
        saga_id="saga",
        update=CrdbSettingsUpdate(
            sites=Sites.of_crdb(clusters=CLUSTERS),
            tree=TREE,
            settings=CrdbSettings(database=password),
            values_set_on_every_site=password,
        ),
    )

    assert ([step.key for step in plan.steps], {step.kind for step in plan.steps}) == (
        ["a/site-values", "b/site-values", "settings", *READS_BEFORE, *READS_AFTER],
        {StepKind.COMPENSATABLE},
    )
