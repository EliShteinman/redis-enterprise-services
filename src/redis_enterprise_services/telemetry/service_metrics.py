from opentelemetry.metrics import Counter, Histogram, Meter, UpDownCounter, get_meter

from redis_enterprise_services.consts.metrics import (
    CLUSTER_REQUEST_SECONDS_BUCKETS,
    METER_NAME,
    OPERATION_SECONDS_BUCKETS,
    SECONDS,
    WAIT_SECONDS_BUCKETS,
)
from redis_enterprise_services.enums.measured_result import (
    ClusterRequestResult,
    CompensationResult,
    LockResult,
)
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.enums.saga import FailureCategory, StepOutcome
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError

METER: Meter = get_meter(name=METER_NAME)

OPERATIONS_RUNNING: UpDownCounter = METER.create_up_down_counter(
    name="res.operation.running", unit="{operation}", description="Operations that run now."
)
OPERATION_QUEUE_DURATION: Histogram = METER.create_histogram(
    name="res.operation.queue.duration",
    unit=SECONDS,
    description="How long an accepted operation waited for a free worker.",
    explicit_bucket_boundaries_advisory=WAIT_SECONDS_BUCKETS,
)
OPERATION_DURATION: Histogram = METER.create_histogram(
    name="res.operation.duration",
    unit=SECONDS,
    description="How long an operation ran, by how it ended.",
    explicit_bucket_boundaries_advisory=OPERATION_SECONDS_BUCKETS,
)
OPERATIONS_ENDED: Counter = METER.create_counter(
    name="res.operation.ended", unit="{operation}", description="Operations that ended, by how they ended."
)
OPERATIONS_NEVER_RUN: Counter = METER.create_counter(
    name="res.operation.never_run",
    unit="{operation}",
    description="Accepted operations the service rejected because it could not run them, as it was stopping.",
)
OPERATIONS_ABANDONED: Counter = METER.create_counter(
    name="res.operation.abandoned",
    unit="{operation}",
    description="Operations left by a pod that stopped, by the status they were closed with.",
)
REQUESTS_REFUSED: Counter = METER.create_counter(
    name="res.request.refused",
    unit="{request}",
    description="Requests answered at once with an error, by route and error code.",
)
STEP_DURATION: Histogram = METER.create_histogram(
    name="res.step.duration",
    unit=SECONDS,
    description="How long a step took with its retries, by how it ended.",
    explicit_bucket_boundaries_advisory=OPERATION_SECONDS_BUCKETS,
)
STEP_ATTEMPTS_FAILED: Counter = METER.create_counter(
    name="res.step.failed_attempts", unit="{attempt}", description="Failed attempts of steps, by their error."
)
COMPENSATIONS: Counter = METER.create_counter(
    name="res.step.compensations", unit="{step}", description="Steps undone, and steps whose undo failed."
)
LOCK_WAIT_DURATION: Histogram = METER.create_histogram(
    name="res.lock.wait.duration",
    unit=SECONDS,
    description="How long an operation waited for the locks of its databases.",
    explicit_bucket_boundaries_advisory=WAIT_SECONDS_BUCKETS,
)
CLUSTER_REQUEST_DURATION: Histogram = METER.create_histogram(
    name="res.cluster.request.duration",
    unit=SECONDS,
    description="How long a cluster took to answer one request, by cluster, route and result.",
    explicit_bucket_boundaries_advisory=CLUSTER_REQUEST_SECONDS_BUCKETS,
)


def count_operation_start(*, name: OperationName, waited_seconds: float) -> None:
    OPERATIONS_RUNNING.add(amount=1, attributes={"operation": name})
    OPERATION_QUEUE_DURATION.record(amount=waited_seconds, attributes={"operation": name})


def count_operation_stop(*, name: OperationName) -> None:
    OPERATIONS_RUNNING.add(amount=-1, attributes={"operation": name})


def count_operation_end(
    *, name: OperationName, status: OperationStatus, error_code: str | None, seconds: float
) -> None:
    OPERATION_DURATION.record(amount=seconds, attributes={"operation": name, "status": status})
    OPERATIONS_ENDED.add(
        amount=1, attributes={"operation": name, "status": status, "error_code": error_code or ""}
    )


def count_operation_never_run() -> None:
    OPERATIONS_NEVER_RUN.add(amount=1)


def count_abandoned_operation(*, status: OperationStatus) -> None:
    OPERATIONS_ABANDONED.add(amount=1, attributes={"status": status})


def count_refused_request(*, route: str, error_code: str) -> None:
    REQUESTS_REFUSED.add(amount=1, attributes={"route": route, "error_code": error_code})


def count_step_end(*, step: str, outcome: StepOutcome, seconds: float) -> None:
    STEP_DURATION.record(amount=seconds, attributes={"step": step, "outcome": outcome})


def count_failed_step_attempt(
    *, step: str, error: RedisEnterpriseServicesError, category: FailureCategory
) -> None:
    STEP_ATTEMPTS_FAILED.add(
        amount=1,
        attributes={
            "step": step,
            "category": category,
            "error_code": error.code,
            "cluster_error_code": cluster_error_code_of(error=error),
        },
    )


def count_compensation(*, step: str, result: CompensationResult) -> None:
    COMPENSATIONS.add(amount=1, attributes={"step": step, "result": result})


def count_lock_wait(*, result: LockResult, seconds: float) -> None:
    LOCK_WAIT_DURATION.record(amount=seconds, attributes={"result": result})


def count_cluster_request(
    *,
    cluster: str,
    method: str,
    route: str,
    result: ClusterRequestResult,
    error: RedisEnterpriseServicesError | None,
    seconds: float,
) -> None:
    CLUSTER_REQUEST_DURATION.record(
        amount=seconds,
        attributes={
            "cluster": cluster,
            "method": method,
            "route": route,
            "result": result,
            **error_codes(error=error),
        },
    )


def error_codes(*, error: RedisEnterpriseServicesError | None) -> dict[str, str]:
    return {
        "error_code": error.code if error else "",
        "cluster_error_code": cluster_error_code_of(error=error) if error else "",
    }


def cluster_error_code_of(*, error: RedisEnterpriseServicesError) -> str:
    return (error.cluster.error_code if error.cluster else None) or ""
