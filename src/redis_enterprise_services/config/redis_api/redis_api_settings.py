from datetime import timedelta
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.enums.cluster import ClusterApiScheme
from redis_enterprise_services.sequences.repeated_values import reject_repeated


class WaitSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poll_interval: PositiveDuration
    timeout: PositiveDuration


class ActionWaitSettings(WaitSettings):
    poll_interval: PositiveDuration = timedelta(milliseconds=500)
    timeout: PositiveDuration = timedelta(seconds=60)


class DatabaseWaitSettings(WaitSettings):
    poll_interval: PositiveDuration = timedelta(seconds=1)
    timeout: PositiveDuration = timedelta(seconds=120)


class DatabaseTag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=r'^[^&<>"]+$')
    value: str


def reject_repeated_tag_keys(tags: list[DatabaseTag]) -> list[DatabaseTag]:
    reject_repeated(what="default tag keys", values=[tag.key for tag in tags])
    return tags


class ClusterApiFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str = "status"
    error_code: str = "error_code"


class FieldsQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = "fields"
    separator: str = ","


class ClusterApiSettings(TopicSettings):
    section: ClassVar[str] = "cluster_api"
    model_config = topic_config(section=section)

    scheme: ClusterApiScheme = ClusterApiScheme.HTTPS
    fields: ClusterApiFields = Field(default_factory=ClusterApiFields)
    fields_query: FieldsQuery = Field(default_factory=FieldsQuery)
    transient_error_codes: frozenset[str] = frozenset({"busy", "db_busy", "wrong_cluster_state_id"})


class ActionSettings(TopicSettings):
    section: ClassVar[str] = "action"
    model_config = topic_config(section=section)

    item_path: str = "/v1/actions/{uid}"
    completed_status: str = "completed"
    failed_statuses: frozenset[str] = frozenset({"failed", "cancelled", "aborted"})

    wait: ActionWaitSettings = Field(default_factory=ActionWaitSettings)


class DatabaseSettings(TopicSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)] = Field(
        default_factory=list
    )
    wait: DatabaseWaitSettings = Field(default_factory=DatabaseWaitSettings)
