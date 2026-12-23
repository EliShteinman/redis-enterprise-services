from datetime import timedelta
from typing import Annotated, ClassVar, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from redis_enterprise_services.config.field_types import PositiveDuration
from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.models.database_tag import DatabaseTag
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


class DatabaseUpgradeWaitSettings(WaitSettings):
    poll_interval: PositiveDuration = timedelta(seconds=1)
    timeout: PositiveDuration = timedelta(seconds=600)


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
    upgrade_wait: DatabaseUpgradeWaitSettings = DatabaseUpgradeWaitSettings()


class CrdbTaskWaitSettings(WaitSettings):
    poll_interval: PositiveDuration = timedelta(seconds=2)
    timeout: PositiveDuration = timedelta(seconds=600)


class CrdbTaskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_ttl: PositiveDuration = timedelta(days=1)
    wait: CrdbTaskWaitSettings = CrdbTaskWaitSettings()

    @model_validator(mode="after")
    def reject_a_result_that_expires_during_the_wait(self) -> Self:
        if self.result_ttl <= self.wait.timeout:
            raise ValueError("result_ttl must be longer than wait.timeout")
        return self


class CrdbSettings(TopicSettings):
    section: ClassVar[str] = "crdb"
    model_config = topic_config(section=section)

    task: CrdbTaskSettings = CrdbTaskSettings()
