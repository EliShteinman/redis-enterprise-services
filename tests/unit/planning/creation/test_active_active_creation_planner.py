from pydantic import BaseModel, JsonValue, SecretStr

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    ActiveActiveDefaults,
    CrdbCreationSettings,
    DatabaseDefaultsSettings,
    PersistenceValues,
    SingleSiteDefaults,
)
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.cluster_objects import CreatedResource, NamedResource
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.enums.cluster import ClusterType, Environment, RoleManagement
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.models.role_permission import RolePermission
from redis_enterprise_services.planning.creation.active_active_creation_planner import (
    ActiveActiveCreationPlanner,
)
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_spec import ActiveActiveSpec, CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbInput
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput

NY: str = "redis.ny.example.com"
TLV: str = "redis.tlv.example.com"
ADMIN: ClusterCredentials = ClusterCredentials(username="admin", password=SecretStr("secret"))
DEFAULT_USER_PASSWORD: SecretStr = SecretStr("default-user-secret")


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


NO_PERSISTENCE_VALUES: PersistenceValues = PersistenceValues(aof=DatabaseValues(), snapshot=DatabaseValues())
USER_RESOURCES: UserResourcesSettings = UserResourcesSettings(
    acl_name_template="{database}-{user}-acl",
    role_name_template="{database}-{user}-role",
    role_management=RoleManagement.DB_VIEWER,
)
PLANNER: ActiveActiveCreationPlanner = ActiveActiveCreationPlanner(
    resource_naming=UserResourceNaming(settings=USER_RESOURCES),
    database_defaults=DatabaseDefaults(
        settings=DatabaseDefaultsSettings(
            single_site=SingleSiteDefaults(
                database=DatabaseValues(),
                persistence_values=NO_PERSISTENCE_VALUES,
                sharding_values=DatabaseValues(),
            ),
            active_active=ActiveActiveDefaults(
                database=DatabaseValues(),
                persistence_values=NO_PERSISTENCE_VALUES,
                sharding_values=DatabaseValues(),
                crdb=CrdbCreationSettings(causal_consistency=False, encryption=False, compression=3),
            ),
        )
    ),
    steps=CreationSteps(
        create_database=IdleStep(),
        create_acl=IdleStep(),
        create_role=IdleStep(),
        create_user=IdleStep(),
        update_database=IdleStep(),
        read_database=IdleStep(),
        role_management=USER_RESOURCES.role_management,
    ),
    active_active_steps=ActiveActiveSteps(
        create_crdb=IdleStep(),
        find_local_instance=IdleStep(),
        update_instances=IdleStep(),
        read_crdb=IdleStep(),
        database_body_builder=DatabaseCreationBodyBuilder(default_tags=[]),
    ),
)
CLUSTERS: list[ConfiguredCluster] = [
    ConfiguredCluster(
        fqdn=NY,
        network="net-a",
        environment=Environment.DEV,
        site="ny",
        type=ClusterType.GENERIC,
        api_url=f"https://{NY}:9443",
        credentials=ADMIN,
        default_user_password=DEFAULT_USER_PASSWORD,
        database_override_levels=[],
        crdb_overrides=CrdbValues(compression=6),
    ),
    ConfiguredCluster(
        fqdn=TLV,
        network="net-a",
        environment=Environment.DEV,
        site="tlv",
        type=ClusterType.GENERIC,
        api_url=f"https://{TLV}:9443",
        credentials=ADMIN,
        default_user_password=DEFAULT_USER_PASSWORD,
        database_override_levels=[],
        crdb_overrides=CrdbValues(compression=1),
    ),
]
SPEC: ActiveActiveSpec = ActiveActiveSpec(
    database=NewDatabase(name="orders", memory_size=104857600),
    users=[DatabaseUserSpec(name="app", password="p1-passw0rd", acl_rule="+@all ~orders:*")],
)


def plan(*, spec: ActiveActiveSpec = SPEC) -> SagaPlan:
    return PLANNER.plan(saga_id="trace-1", sites=Sites.of_crdb(clusters=CLUSTERS), spec=spec)


def step_inputs_by_key(*, spec: ActiveActiveSpec = SPEC) -> dict[str, JsonValue]:
    results: StepResults = StepResults()
    results.keep(key="crdb", result=CreatedCrdb(guid="g"))
    results.keep(key=f"{NY}/local-database", result=LocalCrdbInstance(instance_id=1, db_uid=7))
    results.keep(key=f"{TLV}/local-database", result=LocalCrdbInstance(instance_id=2, db_uid=4))
    for key, uid in {
        f"{NY}/acl/app": 11,
        f"{NY}/role/app": 12,
        f"{TLV}/acl/app": 21,
        f"{TLV}/role/app": 22,
    }.items():
        results.keep(
            key=key,
            result=CreatedResource(
                uid=uid, name=key, action_uid=None, fields=NamedResource(uid=uid, name=key)
            ),
        )
    return {step.key: step.prepare(step_results=results).step_input for step in plan(spec=spec).steps}


def test_the_crdb_comes_first_then_each_site_then_one_permissions_patch_then_the_reads() -> None:
    assert [step.key for step in plan().steps] == [
        "crdb",
        f"{NY}/local-database",
        f"{TLV}/local-database",
        f"{NY}/acl/app",
        f"{NY}/role/app",
        f"{NY}/user/app",
        f"{TLV}/acl/app",
        f"{TLV}/role/app",
        f"{TLV}/user/app",
        "permissions",
        f"{NY}/read-database",
        f"{TLV}/read-database",
        "read-crdb",
    ]


def test_each_role_is_limited_to_the_local_database_of_its_site() -> None:
    inputs: dict[str, JsonValue] = step_inputs_by_key()

    assert [inputs[f"{site}/role/app"]["spec"]["database_uids"] for site in (NY, TLV)] == [[7], [4]]  # type: ignore[index]


def test_the_permissions_patch_pairs_each_instance_with_its_own_role_and_acl() -> None:
    patch: UpdateCrdbInstancesInput = UpdateCrdbInstancesInput.model_validate(
        obj=step_inputs_by_key()["permissions"]
    )

    assert patch.values_by_instance == {
        1: DatabaseFields(roles_permissions=[RolePermission(role_uid=12, redis_acl_uid=11)]),
        2: DatabaseFields(roles_permissions=[RolePermission(role_uid=22, redis_acl_uid=21)]),
    }


def test_the_crdb_check_expects_what_is_sent_without_secrets() -> None:
    check: ReadCrdbInput = ReadCrdbInput.model_validate(obj=step_inputs_by_key()["read-crdb"])

    assert check.expected_config == CrdbDatabaseConfig(
        name="orders", memory_size=104857600, default_user=True, tags=[]
    )


def test_the_crdb_check_expects_the_sync_settings_that_are_sent() -> None:
    assert step_inputs_by_key()["read-crdb"]["expected_settings"] == {  # type: ignore[index]
        "causal_consistency": False,
        "encryption": False,
        "compression": 6,
    }


def test_the_crdb_is_created_with_the_crdb_settings_of_the_coordinator() -> None:
    assert step_inputs_by_key()["crdb"]["settings"] == {  # type: ignore[index]
        "causal_consistency": False,
        "encryption": False,
        "compression": 6,
    }


SPEC_WITH_CRDB: ActiveActiveSpec = SPEC.model_copy(
    update={"crdb": CrdbSpec(causal_consistency=True, compression=2)}
)
REQUESTED_OVER_CONFIGURED: dict[str, JsonValue] = {
    "causal_consistency": True,
    "encryption": False,
    "compression": 2,
}


def test_the_crdb_is_created_with_the_crdb_settings_of_the_request() -> None:
    assert step_inputs_by_key(spec=SPEC_WITH_CRDB)["crdb"]["settings"] == REQUESTED_OVER_CONFIGURED  # type: ignore[index]


def test_the_crdb_check_expects_the_crdb_settings_of_the_request() -> None:
    assert (
        step_inputs_by_key(spec=SPEC_WITH_CRDB)["read-crdb"]["expected_settings"]  # type: ignore[index]
        == REQUESTED_OVER_CONFIGURED
    )


def test_the_plan_locks_the_database_and_users_on_every_site() -> None:
    assert plan().lock_keys == [
        f"https://{NY}:9443/database/orders",
        f"https://{NY}:9443/user/app",
        f"https://{TLV}:9443/database/orders",
        f"https://{TLV}:9443/user/app",
    ]
