from redis_enterprise_services.dtos.steps.created_crdb import CreatedCrdb
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.planning.keys import CRDB_STEP_KEY, LOCAL_DATABASE_STEP_KEY
from redis_enterprise_services.planning.site import SiteKeys
from redis_enterprise_services.saga.plan.step_results import StepResults


def created_crdb_of(*, step_results: StepResults) -> CreatedCrdb:
    return step_results.result_of(key=CRDB_STEP_KEY, result_type=CreatedCrdb)


def local_instance_of(*, step_results: StepResults, keys: SiteKeys) -> LocalCrdbInstance:
    return step_results.result_of(
        key=keys.of(step_key=LOCAL_DATABASE_STEP_KEY),
        result_type=LocalCrdbInstance,
    )


def local_database_uid(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).db_uid


def local_instance_id(*, step_results: StepResults, keys: SiteKeys) -> int:
    return local_instance_of(step_results=step_results, keys=keys).instance_id
