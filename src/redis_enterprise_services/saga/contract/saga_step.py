from typing import Protocol

from pydantic import BaseModel

from redis_enterprise_services.enums.saga import StepKind


class KeepResult[TResult](Protocol):
    def __call__(self, *, result: TResult) -> None: ...


class SagaStep[TInput: BaseModel, TResult: BaseModel](Protocol):
    @property
    def kind(self) -> StepKind: ...

    @property
    def name(self) -> str:
        return type(self).__name__

    def execute(self, *, step_input: TInput, keep_result: KeepResult[TResult]) -> None: ...

    def find_outcome(
        self,
        *,
        step_input: TInput,
        kept_result: TResult | None,
        keep_result_if_none_kept: KeepResult[TResult],
    ) -> TResult | None: ...

    def compensate(self, *, step_input: TInput, result: TResult) -> None: ...
