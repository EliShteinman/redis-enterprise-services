from collections.abc import Generator
from contextlib import contextmanager

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging import LoggingInstrumentor  # pyright: ignore[reportMissingTypeStubs]
from opentelemetry.instrumentation.propagators import (
    TraceResponsePropagator,
    set_global_response_propagator,  # pyright: ignore[reportUnknownVariableType]
)
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from redis_enterprise_services.config.service.telemetry_settings import TelemetrySettings
from redis_enterprise_services.consts.otlp import OTLP_METRICS_PATH, OTLP_TRACES_PATH

MILLISECONDS_PER_SECOND: int = 1000


@contextmanager
def installed_telemetry(*, settings: TelemetrySettings) -> Generator[None]:
    resource: Resource = Resource.create(attributes={SERVICE_NAME: settings.service_name})
    tracer_provider: TracerProvider = build_tracer_provider(settings=settings, resource=resource)
    meter_provider: MeterProvider = build_meter_provider(settings=settings, resource=resource)
    trace.set_tracer_provider(tracer_provider=tracer_provider)
    metrics.set_meter_provider(meter_provider=meter_provider)
    instrument_libraries(tracer_provider=tracer_provider, meter_provider=meter_provider)
    try:
        yield
    finally:
        tracer_provider.shutdown()
        meter_provider.shutdown()


def instrument_libraries(*, tracer_provider: TracerProvider, meter_provider: MeterProvider) -> None:
    LoggingInstrumentor().instrument(
        tracer_provider=tracer_provider, inject_trace_context=True, enable_log_auto_instrumentation=False
    )
    set_global_response_propagator(propagator=TraceResponsePropagator())
    RequestsInstrumentor().instrument(tracer_provider=tracer_provider, meter_provider=meter_provider)


def build_tracer_provider(*, settings: TelemetrySettings, resource: Resource) -> TracerProvider:
    provider: TracerProvider = TracerProvider(resource=resource)
    endpoint: str | None = settings.export_endpoint()
    if endpoint is None:
        return provider
    exporter: OTLPSpanExporter = OTLPSpanExporter(endpoint=endpoint + OTLP_TRACES_PATH)
    provider.add_span_processor(span_processor=BatchSpanProcessor(span_exporter=exporter))
    return provider


def build_meter_provider(*, settings: TelemetrySettings, resource: Resource) -> MeterProvider:
    endpoint: str | None = settings.export_endpoint()
    if endpoint is None:
        return MeterProvider(resource=resource)
    exporter: OTLPMetricExporter = OTLPMetricExporter(endpoint=endpoint + OTLP_METRICS_PATH)
    reader: MetricReader = PeriodicExportingMetricReader(
        exporter=exporter,
        export_interval_millis=settings.metrics_export_interval.total_seconds() * MILLISECONDS_PER_SECOND,
    )
    return MeterProvider(resource=resource, metric_readers=[reader])
