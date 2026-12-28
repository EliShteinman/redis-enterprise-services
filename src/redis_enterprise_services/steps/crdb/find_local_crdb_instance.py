import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.databases.database_activation_waiter import DatabaseActivationWaiter
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.dtos.steps.local_crdb_instance import LocalCrdbInstance
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.steps.read_only_step import ReadOnlyStep

DB_UID_PATTERN: re.Pattern[str] = re.compile(pattern=r"[0-9]+")


class FindLocalCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    guid: str


class FindLocalCrdbInstanceStep(ReadOnlyStep[FindLocalCrdbInstanceInput, LocalCrdbInstance]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, activation_waiter: DatabaseActivationWaiter) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._activation_waiter: DatabaseActivationWaiter = activation_waiter

    def read(self, *, step_input: FindLocalCrdbInstanceInput) -> LocalCrdbInstance:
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
