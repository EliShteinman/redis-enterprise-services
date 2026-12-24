from functools import partial

from redis_enterprise_services.commands.command_execution import CommandExecution
from redis_enterprise_services.commands.command_kind import CommandKind
from redis_enterprise_services.commands.measured_operation import MeasuredOperation
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.operations.prepared_run import PreparedRun


class CommandStarter[TRequest, TPrepared]:
    def __init__(
        self,
        *,
        name: OperationName,
        kind: CommandKind[TRequest, TPrepared],
        execution: CommandExecution[TPrepared],
        operation_starter: OperationStarter,
    ) -> None:
        self._name: OperationName = name
        self._kind: CommandKind[TRequest, TPrepared] = kind
        self._execution: CommandExecution[TPrepared] = execution
        self._operation_starter: OperationStarter = operation_starter

    def start_once(self, *, trace_id: str, request: TRequest) -> None:
        self._operation_starter.start_once(
            trace_id=trace_id,
            prepare_run=partial(self._prepare_run, trace_id=trace_id, request=request),
        )

    def _prepare_run(self, *, trace_id: str, request: TRequest) -> PreparedRun:
        prepared: TPrepared = self._kind.prepare(request=request)
        return PreparedRun(
            task_name=self._kind.task_name(prepared=prepared),
            task=MeasuredOperation(
                name=self._name,
                run=partial(self._execution.run_and_save, trace_id=trace_id, prepared=prepared),
            ),
        )
