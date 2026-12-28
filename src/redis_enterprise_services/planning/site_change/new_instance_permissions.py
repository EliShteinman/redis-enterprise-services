from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.creation.crdb_step_results import local_instance_of
from redis_enterprise_services.planning.keys import PERMISSIONS_STEP_KEY
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.role_permissions import created_permission_fields
from redis_enterprise_services.planning.site import SiteKeys
from redis_enterprise_services.planning.site_change.site_addition import SiteAddition
from redis_enterprise_services.planning.user_resources import UserResources
from redis_enterprise_services.saga.plan.step_results import StepResults
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesInput


def new_instance_permissions_resources(*, addition: SiteAddition) -> list[PlannedResource]:
    if not addition.users:
        return []
    return [
        PlannedResource(
            step_key=PERMISSIONS_STEP_KEY,
            cluster_url=addition.sites.coordinator.cluster.api_url,
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=addition.tree.name,
            crdb_guid=addition.tree.crdb_guid,
        )
    ]


def new_instance_permissions_input(
    *,
    step_results: StepResults,
    coordinator: ClusterAddress,
    guid: str,
    keys: SiteKeys,
    resources_of_users: list[UserResources],
    task_id: str,
) -> UpdateCrdbInstancesInput:
    values: DatabaseFields = created_permission_fields(
        step_results=step_results, resources_of_users=resources_of_users
    )
    return UpdateCrdbInstancesInput(
        coordinator=coordinator,
        guid=guid,
        values_by_instance={local_instance_of(step_results=step_results, keys=keys).instance_id: values},
        task_id=task_id,
    )
