from redis_enterprise_services.commands.command_execution import CommandExecution
from redis_enterprise_services.commands.command_kind import CommandKind
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.outcome_translator import OutcomeTranslator
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.operations.operation_store import OperationStore
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor


class CommandStarters:
    def __init__(
        self,
        *,
        saga_executor: SagaExecutor,
        operation_store: OperationStore,
        operation_starter: OperationStarter,
    ) -> None:
        self._saga_executor: SagaExecutor = saga_executor
        self._operation_store: OperationStore = operation_store
        self._operation_starter: OperationStarter = operation_starter

    def of[TRequest, TPrepared](
        self, *, kind: CommandKind[TRequest, TPrepared]
    ) -> CommandStarter[TRequest, TPrepared]:
        return CommandStarter(
            kind=kind,
            execution=CommandExecution(
                kind=kind,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=kind),
                operation_store=self._operation_store,
            ),
            operation_starter=self._operation_starter,
        )
