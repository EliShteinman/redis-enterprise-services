from pydantic import JsonValue, ValidationError

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    DatabaseDefaultsSettings,
    DatabaseKindDefaults,
    PersistenceValues,
)
from redis_enterprise_services.databases.new_database import (
    PERSISTENCE_MODE_BY_FIELD,
    SHARD_KEY_REGEX_FIELD,
    SHARDING_FIELD,
    SHARDS_COUNT_FIELD,
    DatabaseOptions,
)
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.spec.database_defaults import (
    DATA_PERSISTENCE_FIELD,
    applies_to_persistence,
    crdb_settings_on_cluster,
    filled_database_values,
    override_values_on_cluster,
)
from redis_enterprise_services.planning.spec.database_level_values import (
    checked_level_values,
    explicit_values,
)
from redis_enterprise_services.planning.spec.validation_issues import issues_text


def reject_invalid_defaults_on_any_cluster(
    *, settings: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> None:
    for kind in DatabaseKind:
        defaults: DatabaseKindDefaults = settings.of_kind(kind=kind)
        reject_invalid_default_values_of_kind(defaults=defaults, kind=kind)
        for cluster in clusters:
            reject_invalid_values_on_cluster(defaults=defaults, kind=kind, cluster=cluster)
    reject_invalid_crdb_settings_on_any_cluster(settings=settings, clusters=clusters)


def reject_invalid_crdb_settings_on_any_cluster(
    *, settings: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> None:
    for cluster in clusters:
        crdb_settings_on_cluster(settings=settings, cluster=cluster, requested_values={})


def reject_invalid_default_values_of_kind(*, defaults: DatabaseKindDefaults, kind: DatabaseKind) -> None:
    try:
        reject_invalid_default_values(defaults=defaults)
    except ConfigurationError as error:
        raise ConfigurationError(message=f"database_defaults.{kind}: {error.message}") from error


def reject_invalid_values_on_cluster(
    *, defaults: DatabaseKindDefaults, kind: DatabaseKind, cluster: ConfiguredCluster
) -> None:
    try:
        reject_cluster_override_of_another_persistence_mode(
            base=checked_level_values(level=defaults.database),
            override=override_values_on_cluster(cluster=cluster, kind=kind),
        )
        reject_invalid_options(
            values=filled_database_values(defaults=defaults, kind=kind, cluster=cluster, requested={})
        )
    except ConfigurationError as error:
        raise ConfigurationError(
            message=f"the database_defaults.{kind} values that apply together on cluster {cluster.fqdn}: "
            f"{error.message}"
        ) from error


def reject_invalid_default_values(*, defaults: DatabaseKindDefaults) -> None:
    reject_sharding_values_that_do_not_complete_sharding(
        sharding_values=explicit_values(values=defaults.sharding_values)
    )
    for values in default_value_sets(defaults=defaults):
        reject_invalid_options(values=values)


def default_value_sets(*, defaults: DatabaseKindDefaults) -> list[dict[str, JsonValue]]:
    return [
        explicit_values(values=defaults.database),
        *persistence_defaults(defaults=defaults),
        {**explicit_values(values=defaults.sharding_values), SHARDING_FIELD: True},
    ]


def persistence_defaults(*, defaults: DatabaseKindDefaults) -> list[dict[str, JsonValue]]:
    persistence_values: PersistenceValues = defaults.persistence_values
    return [
        {DATA_PERSISTENCE_FIELD: mode, **explicit_values(values=persistence_values.of_mode(mode=mode))}
        for mode in PERSISTENCE_MODE_BY_FIELD.values()
    ]


def reject_sharding_values_that_do_not_complete_sharding(*, sharding_values: dict[str, JsonValue]) -> None:
    if SHARDING_FIELD in sharding_values:
        raise ConfigurationError(
            message="database_defaults.sharding_values does not set sharding, it completes a sharded database"
        )
    missing: list[str] = sorted(
        field for field in (SHARD_KEY_REGEX_FIELD, SHARDS_COUNT_FIELD) if field not in sharding_values
    )
    if missing:
        raise ConfigurationError(message=f"database_defaults.sharding_values needs {missing}")


def reject_cluster_override_of_another_persistence_mode(
    *, base: dict[str, JsonValue], override: dict[str, JsonValue]
) -> None:
    mode: JsonValue = {**base, **override}.get(DATA_PERSISTENCE_FIELD)
    foreign: list[str] = sorted(
        field for field in override if not applies_to_persistence(field=field, mode=mode)
    )
    if foreign:
        raise ConfigurationError(
            message=f"database values on a cluster set {foreign}, which do not apply to persistence {mode}"
        )


def reject_invalid_options(*, values: dict[str, JsonValue]) -> None:
    try:
        DatabaseOptions.model_validate(obj=values)
    except ValidationError as error:
        raise ConfigurationError(
            message=f"database defaults {sorted(values)} are not valid: {issues_text(error=error)}"
        ) from error
