from operator import is_not_none

from pydantic import ValidationError

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    DatabaseDefaultsSettings,
    DatabaseKindDefaults,
    PersistenceValues,
)
from redis_enterprise_services.databases.new_database import (
    PERSISTENCE_MODE_BY_FIELD,
    SHARD_KEY_REGEX_FIELD,
    SHARDS_COUNT_FIELD,
    DatabaseOptions,
)
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.database_values import DatabaseValues, DataPersistence
from redis_enterprise_services.planning.spec.database_defaults import (
    fields_of_other_persistence_modes,
    filled_database_values,
    override_values_on_cluster,
)
from redis_enterprise_services.planning.spec.database_level_values import checked_level_values
from redis_enterprise_services.planning.spec.validation_issues import issues_text


def reject_invalid_defaults_on_any_cluster(
    *, settings: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster]
) -> None:
    for kind in DatabaseKind:
        defaults: DatabaseKindDefaults = settings.of_kind(kind=kind)
        reject_invalid_default_values_of_kind(defaults=defaults, kind=kind)
        for cluster in clusters:
            reject_invalid_values_on_cluster(defaults=defaults, kind=kind, cluster=cluster)


def reject_configured_shards_above_limit(
    *, settings: DatabaseDefaultsSettings, clusters: list[ConfiguredCluster], limit: int
) -> None:
    for kind in DatabaseKind:
        defaults: DatabaseKindDefaults = settings.of_kind(kind=kind)
        reject_shards_above_limit(
            values=defaults.sharding_values, limit=limit, place=f"database_defaults.{kind}.sharding_values"
        )
        for cluster in clusters:
            reject_shards_above_limit(
                values=filled_database_values(
                    defaults=defaults, kind=kind, cluster=cluster, requested=DatabaseValues()
                ),
                limit=limit,
                place=f"the database_defaults.{kind} values that apply together on cluster {cluster.fqdn}",
            )


def reject_shards_above_limit(*, values: DatabaseValues, limit: int, place: str) -> None:
    if values.shards_count and values.shards_count > limit:
        raise ConfigurationError(
            message=f"{place}: shards_count {values.shards_count} is above "
            f"request_limits.shards_count_max, {limit}"
        )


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
            values=filled_database_values(
                defaults=defaults, kind=kind, cluster=cluster, requested=DatabaseValues()
            )
        )
    except ConfigurationError as error:
        raise ConfigurationError(
            message=f"the database_defaults.{kind} values that apply together on cluster {cluster.fqdn}: "
            f"{error.message}"
        ) from error


def reject_invalid_default_values(*, defaults: DatabaseKindDefaults) -> None:
    reject_sharding_values_that_do_not_complete_sharding(sharding_values=defaults.sharding_values)
    for values in default_value_sets(defaults=defaults):
        reject_invalid_options(values=values)


def default_value_sets(*, defaults: DatabaseKindDefaults) -> list[DatabaseValues]:
    return [
        defaults.database,
        *persistence_defaults(defaults=defaults),
        defaults.sharding_values.model_copy(update={"sharding": True}),
    ]


def persistence_defaults(*, defaults: DatabaseKindDefaults) -> list[DatabaseValues]:
    persistence_values: PersistenceValues = defaults.persistence_values
    return [
        DatabaseValues(data_persistence=mode).overridden_by(other=persistence_values.of_mode(mode=mode))
        for mode in PERSISTENCE_MODE_BY_FIELD.values()
    ]


def reject_sharding_values_that_do_not_complete_sharding(*, sharding_values: DatabaseValues) -> None:
    if is_not_none(sharding_values.sharding):
        raise ConfigurationError(
            message="database_defaults.sharding_values does not set sharding, it completes a sharded database"
        )
    missing: list[str] = sorted(
        field
        for field in (SHARD_KEY_REGEX_FIELD, SHARDS_COUNT_FIELD)
        if field not in sharding_values.filled_field_names()
    )
    if missing:
        raise ConfigurationError(message=f"database_defaults.sharding_values needs {missing}")


def reject_cluster_override_of_another_persistence_mode(
    *, base: DatabaseValues, override: DatabaseValues
) -> None:
    mode: DataPersistence | None = base.overridden_by(other=override).data_persistence
    foreign: list[str] = sorted(fields_of_other_persistence_modes(values=override, mode=mode))
    if foreign:
        raise ConfigurationError(
            message=f"database values on a cluster set {foreign}, which do not apply to persistence {mode}"
        )


def reject_invalid_options(*, values: DatabaseValues) -> None:
    try:
        DatabaseOptions.model_validate(obj=values.model_dump())
    except ValidationError as error:
        raise ConfigurationError(
            message=f"database defaults {sorted(values.filled_field_names())} are not valid: "
            f"{issues_text(error=error)}"
        ) from error
