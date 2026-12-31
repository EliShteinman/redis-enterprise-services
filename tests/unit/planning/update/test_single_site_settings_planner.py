from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import SecretStr

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_settings_planner import (
    SettingsUpdate,
    SingleSiteSettingsPlanner,
)
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseAfterPivotStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep
from redis_enterprise_services.steps.update_database_irreversibly import UpdateDatabaseIrreversiblyStep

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


def step_of(*, step_type: type, kind: StepKind) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=kind)


@pytest.fixture
def planner() -> SingleSiteSettingsPlanner:
    return SingleSiteSettingsPlanner(
        update_database=step_of(step_type=UpdateDatabaseStep, kind=StepKind.COMPENSATABLE),
        update_database_irreversibly=step_of(step_type=UpdateDatabaseIrreversiblyStep, kind=StepKind.PIVOT),
        read_database_after_pivot=step_of(step_type=ReadDatabaseAfterPivotStep, kind=StepKind.RETRIABLE),
        permissions_steps=PermissionsSteps(
            update_acl=step_of(step_type=UpdateAclStep, kind=StepKind.COMPENSATABLE),
            read_permissions=step_of(step_type=ReadPermissionsStep, kind=StepKind.COMPENSATABLE),
            set_password=step_of(step_type=SetUserPasswordStep, kind=StepKind.RETRIABLE),
        ),
    )


def planned_keys(*, planner: SingleSiteSettingsPlanner, values: DatabaseFields) -> list[str]:
    plan: SagaPlan = planner.plan(
        update=SettingsUpdate(site=Site.alone(cluster=CLUSTER), tree=TREE, values=values)
    )
    return [step.key for step in plan.steps]


@pytest.mark.parametrize(
    argnames=("values", "keys"),
    argvalues=[
        pytest.param(
            DatabaseFields(shards_count=4, memory_size=2147483648),
            ["settings", "read-permissions", "irreversible-settings", "read-database"],
            id="irreversible_last_after_every_reversible_change",
        ),
        pytest.param(
            DatabaseFields(memory_size=2147483648),
            ["settings", "read-permissions", "read-database"],
            id="only_reversible",
        ),
        pytest.param(
            DatabaseFields(shards_count=4),
            ["read-permissions", "irreversible-settings", "read-database"],
            id="only_irreversible",
        ),
    ],
)
def test_the_irreversible_fields_change_only_after_every_reversible_one(
    planner: SingleSiteSettingsPlanner, values: DatabaseFields, keys: list[str]
) -> None:
    assert planned_keys(planner=planner, values=values) == keys
