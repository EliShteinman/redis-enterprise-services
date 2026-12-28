from abc import ABC, abstractmethod

from pydantic import BaseModel

from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep


class ReturnedOutcomeStep[TInput: BaseModel, TResult: BaseModel](SagaStep[TInput, TResult], ABC):
    @abstractmethod
    def look_up_outcome(self, *, step_input: TInput, kept_result: TResult | None) -> TResult | None: ...

    def find_outcome(
        self,
        *,
        step_input: TInput,
        kept_result: TResult | None,
        keep_result_if_none_kept: KeepResult[TResult],
    ) -> TResult | None:
        return self.look_up_outcome(step_input=step_input, kept_result=kept_result)
