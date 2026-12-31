from unittest.mock import MagicMock, create_autospec

from pydantic import SecretStr

from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesStep
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep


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


def step(*, step_type: type) -> MagicMock:
    return create_autospec(spec=step_type, instance=True, kind=StepKind.COMPENSATABLE)


def creation_steps() -> CreationSteps:
    return CreationSteps(
        create_database=step(step_type=CreateResourceStep),
        create_acl=step(step_type=CreateResourceStep),
        create_role=step(step_type=CreateResourceStep),
        create_user=step(step_type=CreateResourceStep),
        update_database=step(step_type=UpdateDatabaseStep),
        read_database=step(step_type=ReadDatabaseStep),
        role_management=UserResourcesSettings.load().role_management,
    )


def active_active_steps() -> ActiveActiveSteps:
    return ActiveActiveSteps(
        create_crdb=step(step_type=CreateCrdbStep),
        find_local_instance=step(step_type=FindLocalCrdbInstanceStep),
        update_instances=step(step_type=UpdateCrdbInstancesStep),
        read_crdb=step(step_type=ReadCrdbStep),
        database_body_builder=MagicMock(),
    )


def permissions_steps() -> PermissionsSteps:
    return PermissionsSteps(
        update_acl=step(step_type=UpdateAclStep),
        read_permissions=step(step_type=ReadPermissionsStep),
        set_password=step(step_type=SetUserPasswordStep),
    )
