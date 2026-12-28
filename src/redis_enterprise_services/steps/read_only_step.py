import logging
from abc import ABC, abstractmethod

from pydantic import BaseModel

from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadOnlyStep[TInput: BaseModel, TResult: BaseModel](SagaStep[TInput, TResult], ABC):
    @abstractmethod
    def read(self, *, step_input: TInput) -> TResult: ...

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: TInput, keep_result: KeepResult[TResult]) -> None:
        keep_result(result=self.read(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: TInput,
        kept_result: TResult | None,
        keep_result_if_none_kept: KeepResult[TResult],
    ) -> TResult | None:
        return kept_result if kept_result else self.read(step_input=step_input)

    def compensate(self, *, step_input: TInput, result: TResult) -> None:
        logger.info(msg=f"nothing to undo for {type(self).__name__}, it only reads")
