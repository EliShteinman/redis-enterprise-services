from typing import Any

from redis_enterprise_services.exceptions.saga import InvalidPlanError
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepRecord
from redis_enterprise_services.saga.plan.planned_step import PlannedStep
from redis_enterprise_services.sequences.repeated_values import repeated_values

type AnyPlannedStep = PlannedStep[Any, Any]


class SagaPlan:
    def __init__(self, *, steps: list[AnyPlannedStep], lock_keys: list[str]) -> None:
        reject_out_of_order_kinds(steps=steps)
        reject_repeated_keys(steps=steps)
        self.steps: list[AnyPlannedStep] = list(steps)
        self.lock_keys: list[str] = list(lock_keys)

    def new_record(self, *, saga_id: str) -> SagaRecord:
        return SagaRecord(
            saga_id=saga_id, steps=[StepRecord(key=step.key, kind=step.kind) for step in self.steps]
        )


def reject_out_of_order_kinds(*, steps: list[AnyPlannedStep]) -> None:
    kinds: list[int] = [step.kind for step in steps]
    if kinds != sorted(kinds):
        raise InvalidPlanError(message=f"steps out of order: {[step.kind.name for step in steps]}")


def reject_repeated_keys(*, steps: list[AnyPlannedStep]) -> None:
    repeated: set[str] = repeated_values(values=[step.key for step in steps])
    if repeated:
        raise InvalidPlanError(message=f"step keys repeat: {sorted(repeated)}")
