from collections.abc import Callable
from http import HTTPMethod
from unittest.mock import MagicMock, create_autospec

import pytest
from fastapi import Request
from fastapi.routing import APIRoute
from opentelemetry import metrics
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, MetricsData
from pydantic import SecretStr

from redis_enterprise_services.api.rejections.rejection_response import rejection_for
from redis_enterprise_services.cluster.cluster_client_api_caller import ClusterClientApiCaller
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.cluster_client.client import ClusterClient
from redis_enterprise_services.commands.command_execution import CommandExecution
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.measured_operation import MeasuredOperation
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.composition.resource_repository_openers import ResourceRepositoryOpeners
from redis_enterprise_services.dtos.cluster.cluster_messages import ClusterCall, ClusterResponse
from redis_enterprise_services.enums.errors import ApiErrorCode
from redis_enterprise_services.enums.operation import FinalizeAbandonedResult, OperationStatus
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.exceptions.cluster_client import ClusterClientUnreachableError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials
from redis_enterprise_services.operations.errors.public_errors import internal_error
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.operations.prepared_run import PreparedRun
from redis_enterprise_services.recovery.abandoned_candidates import AbandonedCandidates
from redis_enterprise_services.recovery.abandoned_finalizer import AbandonedFinalizer
from redis_enterprise_services.recovery.abandoned_sweep import AbandonedSweep
from redis_enterprise_services.recovery.stored_saga import StoredSaga
from redis_enterprise_services.recovery.stored_saga_reader import StoredSagaReader
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.telemetry.installed_telemetry import TEMPORALITY_ELASTICSEARCH_STORES

type Points = list[dict[str, object]]
type PointsOf = Callable[[str], Points]

TARGET: ClusterTarget = ClusterTarget(
    address=ClusterAddress(network="local", api_url="https://cluster.local:9443"),
    credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
)


@pytest.fixture(scope="module")
def reader() -> InMemoryMetricReader:
    reader: InMemoryMetricReader = InMemoryMetricReader(
        preferred_temporality=TEMPORALITY_ELASTICSEARCH_STORES
    )
    metrics.set_meter_provider(meter_provider=MeterProvider(metric_readers=[reader]))
    return reader


@pytest.fixture
def points_of(reader: InMemoryMetricReader) -> PointsOf:
    reader.get_metrics_data()

    def attributes_of_new_points(name: str) -> Points:
        data: MetricsData | None = reader.get_metrics_data()
        assert data
        return [
            dict(point.attributes or {})
            for resource in data.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
            if metric.name == name
            for point in metric.data.data_points
        ]

    return attributes_of_new_points


def ended_operation(*, status: OperationStatus) -> Operation:
    return Operation.failed(trace_id="t", status=status, error=internal_error(), not_rolled_back=None)


def test_an_ended_operation_is_counted_by_its_name_status_and_error(points_of: PointsOf) -> None:
    MeasuredOperation(
        name=OperationName.CRDB_CREATION,
        run=lambda: ended_operation(status=OperationStatus.REQUIRES_MANUAL_INTERVENTION),
    )()

    assert points_of("res.operation.ended") == [
        {
            "operation": "crdb_creation",
            "status": "requires_manual_intervention",
            "error_code": "internal_error",
        }
    ]


def test_an_operation_that_raises_no_longer_counts_as_running(reader: InMemoryMetricReader) -> None:
    def fail() -> Operation:
        raise RuntimeError

    with pytest.raises(expected_exception=RuntimeError):
        MeasuredOperation(name=OperationName.CRDB_UPGRADE, run=fail)()

    data: MetricsData | None = reader.get_metrics_data()
    assert data
    assert [
        getattr(point, "value", None)
        for metric in data.resource_metrics[0].scope_metrics[0].metrics
        if metric.name == "res.operation.running"
        for point in metric.data.data_points
        if dict(point.attributes or {}) == {"operation": "crdb_upgrade"}
    ] == [0]


@pytest.mark.parametrize(
    argnames=("path", "route"),
    argvalues=[
        ("/v1/bdbs/12/upgrade", "/v1/bdbs/{uid}/upgrade"),
        ("/v1/crdbs/c3ce6189-d303-43e2-8a83-7d41c914e7c2", "/v1/crdbs/{uid}"),
        ("/v1/redis_acls", "/v1/redis_acls"),
    ],
)
def test_a_cluster_request_is_counted_by_its_route_and_never_by_an_uid(
    points_of: PointsOf, path: str, route: str
) -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.return_value = ClusterResponse(
        status_code=409, body={"error_code": "busy"}, cluster_state_id=None
    )

    with pytest.raises(expected_exception=ClusterRejectedRequestError):
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.PUT, path=path)
        )

    assert points_of("res.cluster.request.duration") == [
        {
            "cluster": "cluster.local",
            "method": "PUT",
            "route": route,
            "result": "refused",
            "error_code": "cluster_rejected_request",
            "cluster_error_code": "busy",
        }
    ]


@pytest.mark.parametrize(
    argnames=("failure", "result"),
    argvalues=[
        (ClusterResponse(status_code=404, body=None, cluster_state_id=None), "refused"),
        (ClusterResponse(status_code=503, body=None, cluster_state_id=None), "cluster_failed"),
        (ClusterClientUnreachableError(message="m"), "no_answer"),
        (RuntimeError(), "no_answer"),
    ],
)
def test_a_cluster_that_failed_or_did_not_answer_is_told_apart_from_a_refusal(
    points_of: PointsOf, failure: object, result: str
) -> None:
    transport: MagicMock = create_autospec(spec=ClusterClient, instance=True)
    transport.send.side_effect = [failure]

    with pytest.raises(expected_exception=(RedisEnterpriseServicesError, RuntimeError)):
        ClusterClientApiCaller(cluster_client=transport).send(
            target=TARGET, call=ClusterCall(method=HTTPMethod.GET, path="/v1/bdbs/7")
        )

    assert [point["result"] for point in points_of("res.cluster.request.duration")] == [result]


def run_at_once(*, trace_id: str, prepare_run: Callable[[], PreparedRun]) -> None:
    assert trace_id
    prepare_run().task()


def test_a_started_command_measures_its_run_under_its_name(points_of: PointsOf) -> None:
    execution: MagicMock = create_autospec(spec=CommandExecution, instance=True)
    execution.run_and_save.return_value = ended_operation(status=OperationStatus.ROLLED_BACK)
    operation_starter: MagicMock = create_autospec(spec=OperationStarter, instance=True)
    operation_starter.start_once.side_effect = run_at_once

    CommandStarter[str, str](
        name=OperationName.DATABASE_CREATION,
        kind=MagicMock(),
        execution=execution,
        operation_starter=operation_starter,
    ).start_once(trace_id="t", request="r")

    assert points_of("res.operation.duration") == [
        {"operation": "database_creation", "status": "rolled_back"}
    ]


def test_shared_steps_are_named_by_the_kind_of_object_they_change() -> None:
    connections: MagicMock = create_autospec(spec=ClusterConnections, instance=True)
    openers: ResourceRepositoryOpeners = ResourceRepositoryOpeners(
        connections=connections, kinds=ResourceKinds(default_tags=[])
    )
    waiter: MagicMock = MagicMock()

    assert (
        CreateResourceStep(repositories=openers.database, completion_waiter=waiter).name,
        DeleteResourceStep(repositories=openers.user, completion_waiter=waiter).name,
    ) == ("CreateResourceStep/database", "DeleteResourceStep/user")


def test_a_refused_request_is_counted_by_the_template_of_its_route(points_of: PointsOf) -> None:
    route: APIRoute = APIRoute(path="/v1/operations/{trace_id}", endpoint=lambda: None)
    request: Request = Request(
        scope={"type": "http", "method": "GET", "path": "/v1/operations/7", "headers": [], "route": route}
    )

    rejection_for(request=request, code=ApiErrorCode.VALIDATION_ERROR, message="m")

    assert [point["route"] for point in points_of("res.request.refused")] == ["/v1/operations/{trace_id}"]


def test_a_refused_request_to_an_unknown_path_does_not_count_the_path(points_of: PointsOf) -> None:
    request: Request = Request(scope={"type": "http", "method": "GET", "path": "/any/thing", "headers": []})

    rejection_for(request=request, code=ApiErrorCode.UNAUTHENTICATED, message="m")

    assert points_of("res.request.refused") == [{"route": "unknown", "error_code": "unauthenticated"}]


def test_an_operation_left_by_a_stopped_pod_is_counted_by_the_status_it_was_closed_with(
    points_of: PointsOf,
) -> None:
    candidates: MagicMock = create_autospec(spec=AbandonedCandidates, instance=True)
    candidates.trace_ids.return_value = ["closed-here", "closed-by-another-pod"]
    saga_reader: MagicMock = create_autospec(spec=StoredSagaReader, instance=True)
    saga_reader.find.side_effect = [StoredSaga(raw_json="{}", record=None), None]
    finalizer: MagicMock = create_autospec(spec=AbandonedFinalizer, instance=True)
    finalizer.finalize_if_still_abandoned.side_effect = [
        FinalizeAbandonedResult.FINALIZED,
        FinalizeAbandonedResult.NOT_ABANDONED,
    ]

    AbandonedSweep(candidates=candidates, saga_reader=saga_reader, finalizer=finalizer).sweep()

    assert points_of("res.operation.abandoned") == [{"status": "requires_manual_intervention"}]
