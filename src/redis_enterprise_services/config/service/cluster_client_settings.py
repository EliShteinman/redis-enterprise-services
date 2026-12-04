from datetime import timedelta
from typing import ClassVar

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.urls.url_format import ClusterClientUrl


class ClusterClientSettings(TopicSettings):
    section: ClassVar[str] = "cluster_client"
    model_config = topic_config(section=section)

    url: ClusterClientUrl
    connect_timeout: PositiveDuration = timedelta(seconds=5)
    request_timeout: PositiveDuration = timedelta(seconds=35)
