from collections.abc import Callable
from time import monotonic

from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.telemetry.service_metrics import (
    count_operation_end,
    count_operation_start,
    count_operation_stop,
)


class MeasuredOperation:
    def __init__(self, *, name: OperationName, run: Callable[[], Operation]) -> None:
        self._name: OperationName = name
        self._run: Callable[[], Operation] = run
        self._accepted_at: float = monotonic()

    def __call__(self) -> Operation:
        started_at: float = monotonic()
        count_operation_start(name=self._name, waited_seconds=started_at - self._accepted_at)
        try:
            operation: Operation = self._run()
        finally:
            count_operation_stop(name=self._name)
        count_operation_end(
            name=self._name,
            status=operation.status,
            error_code=operation.error.code if operation.error else None,
            seconds=monotonic() - started_at,
        )
        return operation
