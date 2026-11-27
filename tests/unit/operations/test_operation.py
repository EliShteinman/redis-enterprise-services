from redis_enterprise_services.enums.errors import ErrorKind, PublicErrorCode
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.operation import Operation

KNOWN_FAILURE: PublicError = PublicError(
    code=PublicErrorCode.CLUSTER_TIMEOUT, kind=ErrorKind.KNOWN_FAILURE, message="slow"
)


def test_a_failure_that_needs_manual_intervention_needs_investigation() -> None:
    operation: Operation = Operation.failed(
        trace_id="trace-1", status=OperationStatus.REQUIRES_MANUAL_INTERVENTION, error=KNOWN_FAILURE
    )

    assert operation.error == KNOWN_FAILURE.needing_investigation()
