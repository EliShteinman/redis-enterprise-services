import logging
from abc import ABC

from pydantic import BaseModel

from redis_enterprise_services.saga.contract.saga_step import SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class IrreversibleStep[TInput: BaseModel, TResult: BaseModel](SagaStep[TInput, TResult], ABC):
    def compensate(self, *, step_input: TInput, result: TResult) -> None:
        logger.info(msg=f"{type(self).__name__} is not undone")
