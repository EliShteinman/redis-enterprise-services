from datetime import timedelta
from typing import Annotated, ClassVar, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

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
    crdt: str = "crdt"
    crdt_guid: str = "crdt_guid"
    resources: str = "resources"
    role_uids: str = "role_uids"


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
    list_fields: list[str] = Field(default_factory=lambda: ["uid", "name", "roles_permissions"])
    secret_fields: frozenset[str] = frozenset(
        {"authentication_redis_pass", "authentication_admin_pass", "authentication_sasl_pass"}
    )
    active_status: str = "active"
    creation_failed_status: str = "creation-failed"
    deleting_status: str = "delete-pending"
    busy_error_code: str = "db_busy"
    required_fields: tuple[str, ...] = ("uid", "status", "endpoints")
    endpoints_field: str = "endpoints"
    endpoint_fields: tuple[str, ...] = ("dns_name", "port", "addr")
    order_insensitive_fields: frozenset[str] = frozenset({"roles_permissions"})
    fields_defaulting_to_empty_list: frozenset[str] = frozenset({"roles_permissions"})
    default_tags: Annotated[list[DatabaseTag], AfterValidator(reject_repeated_tag_keys)] = Field(
        default_factory=list
    )
    wait: DatabaseWaitSettings = Field(default_factory=DatabaseWaitSettings)


class CrdbTaskWaitSettings(WaitSettings):
    poll_interval: PositiveDuration = timedelta(seconds=2)
    timeout: PositiveDuration = timedelta(seconds=600)


class CrdbTaskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_path: str = "/v1/crdb_tasks/{uid}"
    id_field: str = "id"
    completed_status: str = "finished"
    failed_statuses: frozenset[str] = frozenset({"failed", "canceled"})
    guid_field: str = "crdb_guid"
    existing_task_error_code: str = "job_exists"
    errors_field: str = "errors"
    error_cluster_field: str = "cluster_name"
    error_code_field: str = "error_code"
    result_ttl: PositiveDuration = timedelta(days=1)
    wait: CrdbTaskWaitSettings = Field(default_factory=CrdbTaskWaitSettings)

    @model_validator(mode="after")
    def reject_a_result_that_expires_during_the_wait(self) -> Self:
        if self.result_ttl <= self.wait.timeout:
            raise ValueError("result_ttl must be longer than wait.timeout")
        return self


class CrdbSettings(TopicSettings):
    section: ClassVar[str] = "crdb"
    model_config = topic_config(section=section)

    collection_path: str = "/v1/crdbs"
    item_path: str = "/v1/crdbs/{uid}"
    list_field: str = "crdbs"
    cluster_added_item_fields: frozenset[str] = frozenset({"isSystem"})
    task: CrdbTaskSettings = Field(default_factory=CrdbTaskSettings)


def missing_list_fields(*, listed: list[str], needed: set[str]) -> set[str]:
    return set() if not listed else needed - set(listed)


def reject_list_fields_the_delete_check_cannot_work_with(
    *, cluster_api: ClusterApiSettings, database: DatabaseSettings, user: UserApiSettings
) -> None:
    fields: ClusterApiFields = cluster_api.fields
    for section, listed, needed in (
        ("database", database.list_fields, {fields.name, fields.roles_permissions}),
        ("user", user.list_fields, {fields.name, fields.role_uids}),
    ):
        missing: set[str] = missing_list_fields(listed=listed, needed=needed)
        if missing:
            raise ValueError(f"{section}.list_fields lacks {sorted(missing)}, which the delete check reads")
