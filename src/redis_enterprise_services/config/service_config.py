from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, JsonValue, TypeAdapter, model_validator

from redis_enterprise_services.config.api_settings import ApiSettings
from redis_enterprise_services.config.background_settings import BackgroundSettings
from redis_enterprise_services.config.cluster_tree import ClusterTree, configured_clusters
from redis_enterprise_services.config.config_files import (
    ConfigSections,
    read_config_files,
    reject_unknown_sections,
)
from redis_enterprise_services.config.database_defaults_settings import (
    DatabaseDefaultsSettings,
    DatabaseKindDefaults,
)
from redis_enterprise_services.config.edge_settings import EdgeSettings
from redis_enterprise_services.config.error_settings import ErrorSettings
from redis_enterprise_services.config.liveness_settings import LivenessSettings
from redis_enterprise_services.config.log_settings import LogSettings
from redis_enterprise_services.config.naming_settings import NamingSettings
from redis_enterprise_services.config.redis_api_settings import (
    AclApiSettings,
    ActionSettings,
    ClusterApiSettings,
    CrdbSettings,
    DatabaseSettings,
    RoleApiSettings,
    UserApiSettings,
)
from redis_enterprise_services.config.redis_names_settings import RedisNamesSettings
from redis_enterprise_services.config.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.saga_settings import SagaSettings
from redis_enterprise_services.config.server_settings import ServerSettings
from redis_enterprise_services.config.state_settings import StateSettings
from redis_enterprise_services.config.telemetry_settings import TelemetrySettings
from redis_enterprise_services.config.topic_settings import TopicSettings
from redis_enterprise_services.config.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.configured_cluster import ConfiguredCluster


class ServiceConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    log: LogSettings
    api: ApiSettings
    server: ServerSettings
    telemetry: TelemetrySettings
    edge: EdgeSettings
    state: StateSettings
    saga: SagaSettings
    background: BackgroundSettings
    liveness: LivenessSettings
    errors: ErrorSettings
    cluster_api: ClusterApiSettings
    action: ActionSettings
    database: DatabaseSettings
    crdb: CrdbSettings
    acl: AclApiSettings
    role: RoleApiSettings
    user: UserApiSettings
    database_defaults: DatabaseDefaultsSettings
    redis_names: RedisNamesSettings
    redis_rules: RedisRulesSettings
    naming: NamingSettings
    user_resources: UserResourcesSettings
    clusters: list[ConfiguredCluster]

    @model_validator(mode="after")
    def reject_a_shards_count_redis_does_not_allow(self) -> Self:
        defaults: list[DatabaseKindDefaults] = [
            self.database_defaults.single_site,
            self.database_defaults.active_active,
        ]
        configured: list[JsonValue] = [
            level.get("shards_count")
            for level in [
                *(values for kind in defaults for values in (kind.database, kind.sharding_values)),
                *(
                    level
                    for cluster in self.clusters
                    for level in [
                        *cluster.database_override_levels,
                        *cluster.active_active_database_override_levels,
                    ]
                ),
            ]
        ]
        refused: list[JsonValue] = [
            value
            for value in configured
            if isinstance(value, int) and value > self.redis_rules.shards_count_max
        ]
        if refused:
            raise ValueError(f"shards_count {refused} is above redis_rules.shards_count_max")
        return self

    @model_validator(mode="after")
    def reject_a_crdb_compression_redis_does_not_allow(self) -> Self:
        configured: list[JsonValue] = [
            self.database_defaults.active_active.crdb.compression,
            *(
                cluster.crdb_overrides["compression"]
                for cluster in self.clusters
                if "compression" in cluster.crdb_overrides
            ),
        ]
        refused: list[JsonValue] = [
            value
            for value in configured
            if not (isinstance(value, int) and self.redis_rules.compression_is_allowed(compression=value))
        ]
        if refused:
            raise ValueError(
                f"CRDB compression {refused} is outside redis_rules "
                f"{self.redis_rules.crdb_compression_min}..{self.redis_rules.crdb_compression_max}"
            )
        return self

    @model_validator(mode="after")
    def reject_list_fields_the_delete_check_cannot_work_with(self) -> Self:
        fields = self.cluster_api.fields
        for section, listed, needed in (
            ("database", self.database.list_fields, {fields.name, fields.roles_permissions}),
            ("user", self.user.list_fields, {fields.name, fields.role_uids}),
        ):
            missing: set[str] = missing_list_fields(listed=listed, needed=needed)
            if missing:
                raise ValueError(
                    f"{section}.list_fields lacks {sorted(missing)}, which the delete check reads"
                )
        return self

    @model_validator(mode="after")
    def reject_a_name_limit_redis_does_not_allow(self) -> Self:
        redis_limit: int = self.redis_names.database.max_length
        if self.naming.database.max_length > redis_limit:
            raise ValueError(
                f"naming.database.max_length {self.naming.database.max_length} "
                f"is above the Redis limit of {redis_limit}"
            )
        return self


def missing_list_fields(*, listed: list[str], needed: set[str]) -> set[str]:
    return set() if not listed else needed - set(listed)


def load_topic[T: TopicSettings](topic: type[T], *, sections: ConfigSections) -> T:
    values: JsonValue = sections.get(topic.section) or {}
    if not isinstance(values, dict):
        raise ValueError(f"config section {topic.section} is not a mapping")
    return topic(**values)


def load_service_config(*, config_dir: Path) -> ServiceConfig:
    sections: ConfigSections = read_config_files(config_dir=config_dir)
    reject_unknown_sections(sections=sections, known=set(ServiceConfig.model_fields))
    cluster_api: ClusterApiSettings = load_topic(ClusterApiSettings, sections=sections)
    tree: ClusterTree = TypeAdapter(ClusterTree).validate_python(sections.get("clusters"))
    return ServiceConfig(
        log=load_topic(LogSettings, sections=sections),
        api=load_topic(ApiSettings, sections=sections),
        server=load_topic(ServerSettings, sections=sections),
        telemetry=load_topic(TelemetrySettings, sections=sections),
        edge=load_topic(EdgeSettings, sections=sections),
        state=load_topic(StateSettings, sections=sections),
        saga=load_topic(SagaSettings, sections=sections),
        background=load_topic(BackgroundSettings, sections=sections),
        liveness=load_topic(LivenessSettings, sections=sections),
        errors=load_topic(ErrorSettings, sections=sections),
        cluster_api=cluster_api,
        action=load_topic(ActionSettings, sections=sections),
        database=load_topic(DatabaseSettings, sections=sections),
        crdb=load_topic(CrdbSettings, sections=sections),
        acl=load_topic(AclApiSettings, sections=sections),
        role=load_topic(RoleApiSettings, sections=sections),
        user=load_topic(UserApiSettings, sections=sections),
        database_defaults=load_topic(DatabaseDefaultsSettings, sections=sections),
        redis_names=load_topic(RedisNamesSettings, sections=sections),
        redis_rules=load_topic(RedisRulesSettings, sections=sections),
        naming=load_topic(NamingSettings, sections=sections),
        user_resources=load_topic(UserResourcesSettings, sections=sections),
        clusters=configured_clusters(tree=tree, api_scheme=cluster_api.scheme),
    )
