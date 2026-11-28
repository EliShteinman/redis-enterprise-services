from typing import ClassVar

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls import BaseUrl


class TelemetrySettings(TopicSettings):
    section: ClassVar[str] = "telemetry"
    model_config = topic_config(section=section)

    service_name: str
    export_enabled: bool
    otlp_endpoint: BaseUrl
    traces_path: str
    metrics_path: str
    metrics_export_interval: PositiveDuration
