from typing import Protocol

from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.planned import PlannedResource
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan


class CreationKind[TRequest, TPrepared](Protocol):
    def prepare(self, *, creation_request: TRequest) -> TPrepared: ...

    def task_name(self, *, prepared_creation: TPrepared) -> str: ...

    def plan(self, *, trace_id: str, prepared_creation: TPrepared) -> SagaPlan: ...

    def ensure_names_free(self, *, prepared_creation: TPrepared) -> None: ...

    def fallback_cluster_url(self, *, prepared_creation: TPrepared) -> str: ...

    def database_result(
        self, *, prepared_creation: TPrepared, record: SagaRecord
    ) -> DatabaseResult | ActiveActiveDatabaseResult: ...

    def planned_resources(self, *, prepared_creation: TPrepared) -> dict[str, PlannedResource]: ...

    def cluster_of_step(self, *, prepared_creation: TPrepared, step_key: str) -> ConfiguredCluster: ...
