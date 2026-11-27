from typing import Protocol

from pydantic import BaseModel

from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.saga.contract.saga_step import SagaStep
from redis_enterprise_services.saga.plan.prepared_saga_step import PreparedSagaStep
from redis_enterprise_services.saga.plan.step_results import StepResults


class BuildInput[TInput](Protocol):
    def __call__(self, *, step_results: StepResults) -> TInput: ...


class PlannedStep[TInput: BaseModel, TResult: BaseModel]:
    def __init__(self, *, key: str, step: SagaStep[TInput, TResult], build_input: BuildInput[TInput]) -> None:
        self.key: str = key
        self.step: SagaStep[TInput, TResult] = step
        self.build_input: BuildInput[TInput] = build_input

    @property
    def kind(self) -> StepKind:
        return self.step.kind

    def prepare(self, *, step_results: StepResults) -> PreparedSagaStep[TInput, TResult]:
        return PreparedSagaStep(
            key=self.key,
            step=self.step,
            step_input=self.build_input(step_results=step_results),
            step_results=step_results,
        )
