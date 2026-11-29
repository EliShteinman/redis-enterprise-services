from datetime import timedelta
from typing import ClassVar, Self

from pydantic import model_validator

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls.url_format import BaseUrl


class TelemetrySettings(TopicSettings):
    section: ClassVar[str] = "telemetry"
    model_config = topic_config(section=section)

    service_name: str = "redis-enterprise-services"
    export_enabled: bool = False
    otlp_endpoint: BaseUrl | None = None
    traces_path: str = "/v1/traces"
    metrics_path: str = "/v1/metrics"
    metrics_export_interval: PositiveDuration = timedelta(seconds=60)

    @model_validator(mode="after")
    def reject_export_without_an_endpoint(self) -> Self:
        if self.export_enabled and self.otlp_endpoint is None:
            raise ValueError("telemetry.otlp_endpoint is required when export_enabled is true")
        return self

    def export_endpoint(self) -> str | None:
        return self.otlp_endpoint if self.export_enabled else None
