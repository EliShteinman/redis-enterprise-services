from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, JsonValue, PlainSerializer, ValidationError

from redis_enterprise_services.enums.saga import ObtainedBy, SagaStatus, StepKind, StepStatus
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.saga import MissingStepRecordError

CLEANLY_ENDED_STATUSES: frozenset[SagaStatus] = frozenset({SagaStatus.SUCCEEDED, SagaStatus.ROLLED_BACK})


NOT_ROLLED_BACK_STEP_STATUSES: frozenset[StepStatus] = frozenset(
    {StepStatus.DONE, StepStatus.UNRESOLVED, StepStatus.COMPENSATING, StepStatus.COMPENSATION_FAILED}
)


def step_kind_by_name(value: object) -> object:
    return StepKind[value] if isinstance(value, str) else value


type StoredStepKind = Annotated[
    StepKind, BeforeValidator(step_kind_by_name), PlainSerializer(lambda kind: kind.name, return_type=str)
]


class StepError(BaseModel):
    code: str
    message: str
    remote_code: str | None = None

    @classmethod
    def from_exception(cls, *, error: RedisEnterpriseServicesError) -> Self:
        return cls(
            code=error.code,
            message=error.message,
            remote_code=error.cluster.error_code if error.cluster else None,
        )

    @classmethod
    def from_input_validation_error(cls, *, error: ValidationError) -> Self:
        return cls(
            code=RedisEnterpriseServicesError.code,
            message=f"cannot build the input: invalid fields {invalid_input_locations(error=error)}",
        )


def invalid_input_locations(*, error: ValidationError) -> list[str]:
    return [".".join(str(part) for part in detail["loc"]) for detail in error.errors(include_input=False)]


class StepRecord(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    key: str
    kind: StoredStepKind
    status: StepStatus = StepStatus.PENDING
    step_input: JsonValue = None
    result: JsonValue = None
    obtained_by: ObtainedBy | None = None
    error: StepError | None = None
    compensation_error: StepError | None = None

    def last_error(self) -> StepError | None:
        return self.compensation_error or self.error


class SagaRecord(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    saga_id: str
    status: SagaStatus = SagaStatus.RUNNING
    steps: list[StepRecord]
    stopped_at: str | None = None

    def step(self, *, key: str) -> StepRecord:
        for step in self.steps:
            if step.key == key:
                return step
        raise MissingStepRecordError(message=f"saga {self.saga_id} has no step {key}")

    def find_step(self, *, key: str | None) -> StepRecord | None:
        return next((step for step in self.steps if step.key == key), None)

    def result_of[Result: BaseModel](self, *, key: str, result_type: type[Result]) -> Result:
        return result_type.model_validate(obj=self.step(key=key).result)

    def stopped_step(self) -> StepRecord | None:
        return self.find_step(key=self.stopped_at)

    def not_rolled_back_steps(self) -> list[StepRecord]:
        return [step for step in self.steps if step.status in NOT_ROLLED_BACK_STEP_STATUSES]

    def has_ended_cleanly(self) -> bool:
        return self.status in CLEANLY_ENDED_STATUSES

    def interrupted_copy(self) -> Self:
        interrupted: Self = self.model_copy(deep=True)
        interrupted.mark_interrupted()
        return interrupted

    def mark_interrupted(self) -> None:
        self.stopped_at = self.stopped_at or interrupted_step_key(steps=self.steps)
        self.status = SagaStatus.REQUIRES_MANUAL_INTERVENTION
        for step in self.steps:
            if step.status is StepStatus.RUNNING:
                step.status = StepStatus.UNRESOLVED


def interrupted_step_key(*, steps: list[StepRecord]) -> str | None:
    running_keys: list[str] = [step.key for step in steps if step.status is StepStatus.RUNNING]
    pending_keys: list[str] = [step.key for step in steps if step.status is StepStatus.PENDING]
    return next(iter(running_keys + pending_keys), None)
