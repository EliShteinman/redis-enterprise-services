from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.cluster import ClusterApiScheme
from redis_enterprise_services.repeated_values import reject_repeated


class WaitSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poll_interval: PositiveDuration
    timeout: PositiveDuration


class DatabaseTag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r'^[^&<>"]+$')
    value: str


def reject_repeated_tag_keys(tags: list[DatabaseTag]) -> list[DatabaseTag]:
    reject_repeated(what="default tag keys", values=[tag.key for tag in tags])
    return tags


class ClusterApiFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str
    error_code: str


class FieldsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    separator: str


class ClusterApiSettings(TopicSettings):
    section: ClassVar[str] = "cluster_api"
    model_config = topic_config(section=section)

    scheme: ClusterApiScheme
    fields: ClusterApiFields
    fields_query: FieldsQuery
    transient_error_codes: frozenset[str]


class ActionSettings(TopicSettings):
    section: ClassVar[str] = "action"
    model_config = topic_config(section=section)

    item_path: str
    completed_status: str
    failed_statuses: frozenset[str]

    wait: WaitSettings


class DatabaseSettings(TopicSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)]
    wait: WaitSettings
