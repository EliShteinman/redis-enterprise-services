from functools import partial

from redis_enterprise_services.creation.creation_execution import CreationExecution
from redis_enterprise_services.creation.creation_kind import CreationKind
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.operations.prepared_run import PreparedRun


class DatabaseCreation[TRequest, TPrepared]:
    def __init__(
        self,
        *,
        kind: CreationKind[TRequest, TPrepared],
        execution: CreationExecution[TPrepared],
        operation_starter: OperationStarter,
    ) -> None:
        self._kind: CreationKind[TRequest, TPrepared] = kind
        self._execution: CreationExecution[TPrepared] = execution
        self._operation_starter: OperationStarter = operation_starter

    def start_once(self, *, trace_id: str, creation_request: TRequest) -> None:
        self._operation_starter.start_once(
            trace_id=trace_id,
            prepare_run=partial(self._prepare_run, trace_id=trace_id, creation_request=creation_request),
        )

    def _prepare_run(self, *, trace_id: str, creation_request: TRequest) -> PreparedRun:
        prepared_creation: TPrepared = self._kind.prepare(creation_request=creation_request)
        return PreparedRun(
            task_name=self._kind.task_name(prepared_creation=prepared_creation),
            task=partial(
                self._execution.run_and_save, trace_id=trace_id, prepared_creation=prepared_creation
            ),
        )
