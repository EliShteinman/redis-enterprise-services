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


class ClusterApiFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: str
    error_code: str
    action_uid: str
    name: str
    memory_size: str
    roles_permissions: str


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


class ResourceApiSettings(TopicSettings):
    collection_path: str
    item_path: str
    unreturned_fields: frozenset[str]
    secret_fields: frozenset[str]
    list_fields: list[str]


class AclApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "acl"
    model_config = topic_config(section=section)


class UserApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "user"
    model_config = topic_config(section=section)


class RoleApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "role"
    model_config = topic_config(section=section)

    database_resource_type: str


class DatabaseSettings(ResourceApiSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    active_status: str
    creation_failed_status: str
    required_fields: tuple[str, ...]
    endpoints_field: str
    endpoint_fields: tuple[str, ...]
    order_insensitive_fields: frozenset[str]
    fields_defaulting_to_empty_list: frozenset[str]
    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)]
    wait: WaitSettings


class CrdbTaskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_path: str
    id_field: str
    completed_status: str
    failed_statuses: frozenset[str]
    guid_field: str
    existing_task_error_code: str
    errors_field: str
    error_cluster_field: str
    error_code_field: str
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

    collection_path: str
    item_path: str
    list_field: str
    cluster_added_item_fields: frozenset[str]
    task: CrdbTaskSettings
