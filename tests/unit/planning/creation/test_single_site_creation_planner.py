import pytest
from pydantic import BaseModel, JsonValue, SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment, RoleManagement
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.planned_creation import planned_single_site_creation
from redis_enterprise_services.planning.creation.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.keys import READ_DATABASE_STEP_KEY
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_spec import DatabaseSpec, DatabaseUserSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults


class IdleStep[TInput: BaseModel, TResult: BaseModel](SagaStep[TInput, TResult]):
    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: TInput, keep_result: KeepResult[TResult]) -> None:
        pass

    def find_outcome(
        self,
        *,
        step_input: TInput,
        kept_result: TResult | None,
        keep_result_if_none_kept: KeepResult[TResult],
    ) -> TResult | None:
        return kept_result

    def compensate(self, *, step_input: TInput, result: TResult) -> None:
        pass


USER_RESOURCES: UserResourcesSettings = UserResourcesSettings(
    acl_name_template="{database}-{user}-acl",
    role_name_template="{database}-{user}-role",
    role_management=RoleManagement.DB_VIEWER,
)
PLANNER: SingleSiteCreationPlanner = SingleSiteCreationPlanner(
    resource_naming=UserResourceNaming(settings=USER_RESOURCES),
    steps=CreationSteps(
        create_database=IdleStep(),
        create_acl=IdleStep(),
        create_role=IdleStep(),
        create_user=IdleStep(),
        update_database=IdleStep(),
        read_database=IdleStep(),
        role_management=USER_RESOURCES.role_management,
    ),
)
CLUSTER: ConfiguredCluster = ConfiguredCluster(
    fqdn="c1",
    network="net-a",
    environment=Environment.DEV,
    site="ny",
    type=ClusterType.GENERIC,
    api_url="https://c1:9443",
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
    default_user_password=SecretStr("default-user-secret"),
    database_override_levels=[],
)
DATABASE: NewDatabase = NewDatabase(name="orders", memory_size=104857600)
USERS: list[DatabaseUserSpec] = [
    DatabaseUserSpec(name="app", password="p1-passw0rd", acl_rule="+@all ~orders:*"),
    DatabaseUserSpec(name="report", password="p2-passw0rd", acl_rule="+@read ~orders:*"),
]
CREATED_UIDS_BY_STEP_KEY: dict[str, int] = {
    "database": 7,
    "acl/app": 11,
    "role/app": 12,
    "acl/report": 21,
    "role/report": 22,
}


def plan(*, users: list[DatabaseUserSpec]) -> SagaPlan:
    return PLANNER.plan(site=Site.alone(cluster=CLUSTER), spec=DatabaseSpec(database=DATABASE, users=users))


PERMISSIONS_OF_BOTH_USERS: DatabaseFields = DatabaseFields(
    roles_permissions=[
        RolePermission(role_uid=12, redis_acl_uid=11),
        RolePermission(role_uid=22, redis_acl_uid=21),
    ]
)


def step_inputs_by_key() -> dict[str, JsonValue]:
    step_results: StepResults = StepResults()
    for key, uid in CREATED_UIDS_BY_STEP_KEY.items():
        step_results.keep(
            key=key,
            result=CreatedResource(
                uid=uid, name=key, action_uid=None, fields=NamedResource(uid=uid, name=key)
            ),
        )
    return {step.key: step.prepare(step_results=step_results).step_input for step in plan(users=USERS).steps}


def fields_in(*, step_key: str, input_field: str) -> DatabaseFields:
    step_input: JsonValue = step_inputs_by_key()[step_key]
    assert isinstance(step_input, dict)
    return DatabaseFields.model_validate(obj=step_input[input_field])


def test_the_database_comes_first_then_each_user_then_permissions_then_the_read_back() -> None:
    assert [step.key for step in plan(users=USERS).steps] == [
        "database",
        "acl/app",
        "role/app",
        "user/app",
        "acl/report",
        "role/report",
        "user/report",
        "permissions",
        "read-database",
    ]


def test_a_database_without_users_is_created_then_read_back() -> None:
    assert [step.key for step in plan(users=[]).steps] == ["database", "read-database"]


def test_the_plan_locks_the_database_and_user_names_on_its_cluster_address() -> None:
    assert plan(users=USERS).lock_keys == [
        "https://c1:9443/database/orders",
        "https://c1:9443/user/app",
        "https://c1:9443/user/report",
    ]


def test_each_acl_is_named_from_the_config_and_carries_the_requested_rules() -> None:
    assert step_inputs_by_key()["acl/report"] == {
        "cluster": {"network": "net-a", "api_url": "https://c1:9443"},
        "spec": {"name": "orders-report-acl", "acl": "+@read ~orders:*"},
    }


def test_each_role_is_limited_to_the_new_database() -> None:
    assert step_inputs_by_key()["role/report"] == {
        "cluster": {"network": "net-a", "api_url": "https://c1:9443"},
        "spec": {"name": "orders-report-role", "management": "db_viewer", "database_uids": [7]},
    }


def test_each_user_gets_its_own_role() -> None:
    assert step_inputs_by_key()["user/report"] == {
        "cluster": {"network": "net-a", "api_url": "https://c1:9443"},
        "spec": {"name": "report", "password": "p2-passw0rd", "role_uids": [22]},
    }


def test_the_permissions_pair_each_role_with_its_own_acl() -> None:
    fields: DatabaseFields = fields_in(step_key="permissions", input_field="values")

    assert fields == PERMISSIONS_OF_BOTH_USERS


def test_the_read_back_must_find_the_permissions_the_update_set() -> None:
    fields: DatabaseFields = fields_in(step_key="read-database", input_field="expected_values")

    assert fields == PERMISSIONS_OF_BOTH_USERS


@pytest.mark.parametrize(argnames="users", argvalues=[[], USERS])
def test_the_planned_resources_name_exactly_the_steps_that_create_something(
    users: list[DatabaseUserSpec],
) -> None:
    assert {
        planned.step_key
        for planned in planned_single_site_creation(
            spec=DatabaseSpec(database=DATABASE, users=users),
            resource_naming=UserResourceNaming(settings=USER_RESOURCES),
            site=Site.alone(cluster=CLUSTER),
        )
    } == {step.key for step in plan(users=users).steps} - {READ_DATABASE_STEP_KEY}
