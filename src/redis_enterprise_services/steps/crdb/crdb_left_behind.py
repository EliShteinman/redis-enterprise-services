from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import CrdbLeftoverUnknownError, CrdbTaskFailedError
from redis_enterprise_services.exceptions.saga import StepNeedsManualInterventionError


class SentCrdbCreation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    name: str
    task_id: str


def ensure_a_failed_task_surely_left_no_crdb(
    *, crdbs: CrdbRepositoryOpener, creation: SentCrdbCreation, task_error: CrdbTaskFailedError
) -> None:
    try:
        ensure_a_failed_task_left_no_crdb(crdbs=crdbs, creation=creation)
    except StepNeedsManualInterventionError:
        raise
    except RedisEnterpriseServicesError as error:
        raise leftover_unknown_error(task_error=task_error, error=error) from error


def ensure_a_failed_task_left_no_crdb(*, crdbs: CrdbRepositoryOpener, creation: SentCrdbCreation) -> None:
    if crdb_name_is_listed(crdbs=crdbs, creation=creation):
        raise failed_task_left_a_crdb_error(creation=creation)


def ensure_an_unknown_task_left_no_crdb(*, crdbs: CrdbRepositoryOpener, creation: SentCrdbCreation) -> None:
    if crdb_name_is_listed(crdbs=crdbs, creation=creation):
        raise unknown_task_left_a_crdb_error(creation=creation)


def crdb_name_is_listed(*, crdbs: CrdbRepositoryOpener, creation: SentCrdbCreation) -> bool:
    return creation.name in crdbs.open(address=creation.coordinator).list_crdb_names()


def leftover_unknown_error(
    *, task_error: CrdbTaskFailedError, error: RedisEnterpriseServicesError
) -> CrdbLeftoverUnknownError:
    return CrdbLeftoverUnknownError(
        message=f"{task_error.message}, and whether it left a CRDB behind could not be read: {error.message}",
        cluster=error.cluster,
    )


def failed_task_left_a_crdb_error(*, creation: SentCrdbCreation) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"CRDB task {creation.task_id} failed, but a CRDB named {creation.name} exists, "
        "so this creation may have left it"
    )


def unknown_task_left_a_crdb_error(*, creation: SentCrdbCreation) -> StepNeedsManualInterventionError:
    return StepNeedsManualInterventionError(
        message=f"CRDB task {creation.task_id} is unknown to the cluster and may have expired, but a CRDB "
        f"named {creation.name} exists, so this creation may have left it"
    )
