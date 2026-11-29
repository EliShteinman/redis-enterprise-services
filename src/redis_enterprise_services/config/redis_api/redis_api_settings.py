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
    action_uid: str = "action_uid"
    name: str = "name"
    memory_size: str = "memory_size"
    roles_permissions: str = "roles_permissions"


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


class ResourceApiSettings(TopicSettings):
    collection_path: str
    item_path: str
    unreturned_fields: frozenset[str] = frozenset()
    secret_fields: frozenset[str] = frozenset()
    list_fields: list[str] = Field(default_factory=list)


class AclApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "acl"
    model_config = topic_config(section=section)

    collection_path: str = "/v1/redis_acls"
    item_path: str = "/v1/redis_acls/{uid}"


class UserApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "user"
    model_config = topic_config(section=section)

    collection_path: str = "/v1/users"
    item_path: str = "/v1/users/{uid}"
    unreturned_fields: frozenset[str] = frozenset({"password"})


class RoleApiSettings(ResourceApiSettings):
    section: ClassVar[str] = "role"
    model_config = topic_config(section=section)

    collection_path: str = "/v1/roles"
    item_path: str = "/v1/roles/{uid}"
    database_resource_type: str = "db"


class DatabaseSettings(ResourceApiSettings):
    section: ClassVar[str] = "database"
    model_config = topic_config(section=section)

    collection_path: str = "/v1/bdbs"
    item_path: str = "/v1/bdbs/{uid}"
    secret_fields: frozenset[str] = frozenset(
        {"authentication_redis_pass", "authentication_admin_pass", "authentication_sasl_pass"}
    )
    active_status: str = "active"
    creation_failed_status: str = "creation-failed"
    required_fields: tuple[str, ...] = ("uid", "status", "endpoints")
    endpoints_field: str = "endpoints"
    endpoint_fields: tuple[str, ...] = ("dns_name", "port", "addr")
    order_insensitive_fields: frozenset[str] = frozenset({"roles_permissions"})
    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)] = Field(
        default_factory=list
    )
    wait: DatabaseWaitSettings = Field(default_factory=DatabaseWaitSettings)
