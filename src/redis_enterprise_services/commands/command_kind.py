from typing import Protocol

from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan


class CommandKind[TRequest, TPrepared](Protocol):
    def prepare(self, *, request: TRequest) -> TPrepared: ...

    def task_name(self, *, prepared: TPrepared) -> str: ...

    def plan(self, *, trace_id: str, prepared: TPrepared) -> SagaPlan: ...

    def check_before_start(self, *, prepared: TPrepared) -> None: ...

    def fallback_cluster_url(self, *, prepared: TPrepared) -> str: ...

    def succeeded_operation(self, *, trace_id: str, prepared: TPrepared, record: SagaRecord) -> Operation: ...

    def remaining_resources(
        self, *, prepared: TPrepared, record: SagaRecord, errors: ErrorSettings
    ) -> list[RemainingResource]: ...

    def database_after_failure(
        self, *, prepared: TPrepared, record: SagaRecord
    ) -> DatabaseResult | ActiveActiveDatabaseResult | None: ...

    def cluster_of_step(self, *, prepared: TPrepared, step_key: str) -> ConfiguredCluster: ...
