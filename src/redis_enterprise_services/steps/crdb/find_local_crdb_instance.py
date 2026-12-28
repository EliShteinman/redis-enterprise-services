import logging
import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)

DB_UID_PATTERN: re.Pattern[str] = re.compile(pattern=r"[0-9]+")


class FindLocalCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    guid: str


class FindLocalCrdbInstanceStep(SagaStep[FindLocalCrdbInstanceInput, LocalCrdbInstance]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, activation_waiter: DatabaseActivationWaiter) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._activation_waiter: DatabaseActivationWaiter = activation_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: FindLocalCrdbInstanceInput, keep_result: KeepResult[LocalCrdbInstance]
    ) -> None:
        keep_result(result=self._active_local_instance(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: FindLocalCrdbInstanceInput,
        kept_result: LocalCrdbInstance | None,
        keep_result_if_none_kept: KeepResult[LocalCrdbInstance],
    ) -> LocalCrdbInstance | None:
        if kept_result:
            return kept_result
        return self._active_local_instance(step_input=step_input)

    def compensate(self, *, step_input: FindLocalCrdbInstanceInput, result: LocalCrdbInstance) -> None:
        logger.info(msg=f"nothing to undo for finding database {result.db_uid} of CRDB {step_input.guid}")

    def _active_local_instance(self, *, step_input: FindLocalCrdbInstanceInput) -> LocalCrdbInstance:
        crdb: Crdb = self._crdbs.open(address=step_input.cluster).read(guid=step_input.guid)
        local: LocalCrdbInstance = local_instance(crdb=crdb, api_url=step_input.cluster.api_url)
        self._activation_waiter.wait_until_active(cluster=step_input.cluster, uid=local.db_uid)
        return local


def local_instance(*, crdb: Crdb, api_url: str) -> LocalCrdbInstance:
    instance: CrdbInstance | None = crdb.instance_on(api_url=api_url)
    if not instance or not instance.db_uid or not DB_UID_PATTERN.fullmatch(instance.db_uid):
        raise IncompleteClusterObjectError(
            message=f"CRDB {crdb.guid} read on {api_url} has no local database there"
        )
    return LocalCrdbInstance(instance_id=instance.id, db_uid=int(instance.db_uid))
