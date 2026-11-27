from typing import Annotated, ClassVar, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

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


class ClusterApiSettings(TopicSettings):
    section: ClassVar[str] = "cluster_api"
    model_config = topic_config(section=section)

    scheme: ClusterApiScheme


class ActionSettings(TopicSettings):
    section: ClassVar[str] = "action"
    model_config = topic_config(section=section)

    wait: WaitSettings


class DatabaseSettings(TopicSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)]
    wait: WaitSettings


class CrdbTaskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_ttl: PositiveDuration
    wait: WaitSettings

    @model_validator(mode="after")
    def reject_a_result_that_expires_during_the_wait(self) -> Self:
        if self.result_ttl <= self.wait.timeout:
            raise ValueError("result_ttl must be longer than wait.timeout")
        return self


class CrdbSettings(TopicSettings):
    section: ClassVar[str] = "crdb"
    model_config = topic_config(section=section)

    task: CrdbTaskSettings
