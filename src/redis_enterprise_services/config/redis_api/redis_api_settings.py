from datetime import timedelta
from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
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


type DefaultTags = Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)]


class ActionSettings(TopicSettings):
    section: ClassVar[str] = "action"
    model_config = topic_config(section=section)

    wait: ActionWaitSettings = ActionWaitSettings()


class DatabaseSettings(TopicSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    default_tags: DefaultTags = Field(default_factory=list)
    wait: DatabaseWaitSettings = DatabaseWaitSettings()
