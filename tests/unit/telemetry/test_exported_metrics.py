import gzip
from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import cast

import pytest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
from opentelemetry.proto.metrics.v1.metrics_pb2 import AggregationTemporality, Metric
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import Resource

from redis_enterprise_services.config.service.telemetry_settings import TelemetrySettings
from redis_enterprise_services.telemetry.installed_telemetry import build_meter_provider


class Collector(HTTPServer):
    def __init__(self) -> None:
        super().__init__(server_address=("127.0.0.1", 0), RequestHandlerClass=CollectorHandler)
        self.metrics: list[Metric] = []


class CollectorHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body: bytes = self.rfile.read(int(self.headers["content-length"]))
        if self.headers.get("content-encoding") == "gzip":
            body = gzip.decompress(data=body)
        request: ExportMetricsServiceRequest = ExportMetricsServiceRequest.FromString(body)
        collector: Collector = cast(Collector, self.server)
        collector.metrics += [
            metric
            for resource in request.resource_metrics
            for scope in resource.scope_metrics
            for metric in scope.metrics
        ]
        self.send_response(code=200)
        self.end_headers()


@pytest.fixture
def collector() -> Generator[Collector]:
    with Collector() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


@pytest.fixture
def exported_duration(collector: Collector) -> Metric:
    provider: MeterProvider = build_meter_provider(
        settings=TelemetrySettings(
            export_enabled=True, otlp_endpoint=f"http://127.0.0.1:{collector.server_port}"
        ),
        resource=Resource.create(),
    )
    provider.get_meter(name="http").create_histogram(name="http.server.duration").record(
        amount=1, attributes={"http.method": "GET", "http.host": "sent-by-the-caller"}
    )
    provider.shutdown()
    return next(metric for metric in collector.metrics if metric.name == "http.server.duration")


def test_durations_are_exported_as_deltas_which_elasticsearch_keeps(exported_duration: Metric) -> None:
    temporality: AggregationTemporality.ValueType = exported_duration.histogram.aggregation_temporality

    assert temporality == AggregationTemporality.AGGREGATION_TEMPORALITY_DELTA


def test_the_host_a_caller_sends_does_not_become_a_label(exported_duration: Metric) -> None:
    labels: list[str] = [label.key for label in exported_duration.histogram.data_points[0].attributes]

    assert labels == ["http.method"]
