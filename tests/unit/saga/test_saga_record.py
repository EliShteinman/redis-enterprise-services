import pytest
from pydantic import BaseModel, ValidationError

from redis_enterprise_services.enums.saga import SagaStatus, StepKind, StepStatus
from redis_enterprise_services.saga.contract.saga_record import SagaRecord, StepError, StepRecord


def running_record() -> SagaRecord:
    return SagaRecord(
        saga_id="trace-1",
        steps=[
            StepRecord(key="database", kind=StepKind.COMPENSATABLE, status=StepStatus.DONE),
            StepRecord(key="acl", kind=StepKind.COMPENSATABLE, status=StepStatus.RUNNING),
            StepRecord(key="role", kind=StepKind.COMPENSATABLE),
        ],
    )


def test_an_interrupted_copy_needs_manual_intervention_and_stops_at_the_running_step() -> None:
    interrupted: SagaRecord = running_record().interrupted_copy()

    assert (interrupted.status, interrupted.stopped_at, interrupted.steps[1].status) == (
        SagaStatus.REQUIRES_MANUAL_INTERVENTION,
        "acl",
        StepStatus.UNRESOLVED,
    )


def test_an_interrupted_copy_leaves_the_original_record_unchanged() -> None:
    original: SagaRecord = running_record()

    original.interrupted_copy()

    assert original == running_record()


@pytest.mark.parametrize(
    argnames=("status", "left_behind"),
    argvalues=[
        (StepStatus.DONE, True),
        (StepStatus.UNRESOLVED, True),
        (StepStatus.COMPENSATING, True),
        (StepStatus.COMPENSATION_FAILED, True),
        (StepStatus.COMPENSATED, False),
        (StepStatus.FAILED, False),
        (StepStatus.PENDING, False),
    ],
)
def test_only_steps_whose_resource_may_remain_are_not_rolled_back(
    status: StepStatus, left_behind: bool
) -> None:
    record: SagaRecord = SagaRecord(
        saga_id="trace-1", steps=[StepRecord(key="database", kind=StepKind.COMPENSATABLE, status=status)]
    )

    assert bool(record.not_rolled_back_steps()) is left_behind


class PortInput(BaseModel):
    port: int


def test_an_input_validation_error_names_the_invalid_fields_without_their_values() -> None:
    with pytest.raises(expected_exception=ValidationError) as raised:
        PortInput.model_validate(obj={"port": "secret-value"})

    step_error: StepError = StepError.from_input_validation_error(error=raised.value)

    assert step_error.message == "cannot build the input: invalid fields ['port']"


def test_a_step_kind_is_stored_by_its_name_and_read_back() -> None:
    stored: str = StepRecord(key="database", kind=StepKind.PIVOT).model_dump_json()

    assert ('"kind":"PIVOT"' in stored, StepRecord.model_validate_json(stored).kind) == (True, StepKind.PIVOT)
