import logging

from pydantic import JsonValue, ValidationError

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    CrdbCreationSettings,
    DatabaseDefaultsSettings,
    DatabaseKindDefaults,
)
from redis_enterprise_services.databases.new_database import PERSISTENCE_MODE_BY_FIELD, NewDatabase
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.planning.spec.database_level_values import (
    checked_level_values,
    explicit_values,
    explicit_values_by_mode,
)
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec
from redis_enterprise_services.planning.spec.sharding_resolution import (
    layered_database_values,
    with_sharding_completed,
)
from redis_enterprise_services.planning.spec.validation_issues import issues_text

logger: logging.Logger = logging.getLogger(name=__name__)

DATA_PERSISTENCE_FIELD: str = "data_persistence"


class DatabaseDefaults:
    def __init__(self, *, settings: DatabaseDefaultsSettings) -> None:
        self._settings: DatabaseDefaultsSettings = settings

    def fill_in(
        self, *, cluster: ConfiguredCluster, requested: NewDatabase, kind: DatabaseKind
    ) -> NewDatabase:
        filled_values: dict[str, JsonValue] = filled_database_values(
            defaults=self._settings.of_kind(kind=kind),
            kind=kind,
            cluster=cluster,
            requested=requested.model_dump(exclude_none=True),
        )
        try:
            return NewDatabase.model_validate(obj=filled_values)
        except ValidationError as error:
            raise invalid_filled_database_error(kind=kind, cluster=cluster, error=error) from error

    def fill_in_changes(
        self, *, cluster: ConfiguredCluster, requested: dict[str, JsonValue], kind: DatabaseKind
    ) -> dict[str, JsonValue]:
        if DATA_PERSISTENCE_FIELD not in requested:
            return requested
        filled_values: dict[str, JsonValue] = filled_database_values(
            defaults=self._settings.of_kind(kind=kind), kind=kind, cluster=cluster, requested=requested
        )
        return {**persistence_settings_of_its_mode(values=filled_values), **requested}

    def crdb_settings(
        self, *, cluster: ConfiguredCluster, requested: CrdbSpec | None
    ) -> CrdbCreationSettings:
        return crdb_settings_on_cluster(
            settings=self._settings, cluster=cluster, requested_values=values_sent_in(requested=requested)
        )


def invalid_filled_database_error(
    *, kind: DatabaseKind, cluster: ConfiguredCluster, error: ValidationError
) -> ConfigurationError:
    return ConfigurationError(
        message=f"the request together with the database_defaults.{kind} values of cluster "
        f"{cluster.fqdn} is not valid: {issues_text(error=error)}"
    )


def filled_database_values(
    *,
    defaults: DatabaseKindDefaults,
    kind: DatabaseKind,
    cluster: ConfiguredCluster,
    requested: dict[str, JsonValue],
) -> dict[str, JsonValue]:
    defaults_on_cluster: dict[str, JsonValue] = merged_default_values(
        defaults=defaults, kind=kind, cluster=cluster
    )
    logger.debug(msg=f"database_defaults.{kind} on cluster {cluster.fqdn}: {defaults_on_cluster}")
    completed: dict[str, JsonValue] = with_sharding_completed(
        values=layered_database_values(layers=[defaults_on_cluster, requested]),
        sharding_values=explicit_values(values=defaults.sharding_values),
    )
    return with_persistence_settings_of_its_mode(
        values=completed,
        persistence_values=explicit_values_by_mode(values_by_mode=defaults.persistence_values),
    )


def merged_default_values(
    *, defaults: DatabaseKindDefaults, kind: DatabaseKind, cluster: ConfiguredCluster
) -> dict[str, JsonValue]:
    return layered_database_values(
        layers=[
            checked_level_values(level=level)
            for level in [defaults.database, *override_levels_on_cluster(cluster=cluster, kind=kind)]
        ]
    )


def override_levels_on_cluster(*, cluster: ConfiguredCluster, kind: DatabaseKind) -> list[DatabaseValues]:
    if kind is DatabaseKind.ACTIVE_ACTIVE:
        return cluster.active_active_database_override_levels
    return cluster.database_override_levels


def override_values_on_cluster(*, cluster: ConfiguredCluster, kind: DatabaseKind) -> dict[str, JsonValue]:
    return {
        name: value
        for level in override_levels_on_cluster(cluster=cluster, kind=kind)
        for name, value in checked_level_values(level=level).items()
    }


def values_sent_in(*, requested: CrdbSpec | None) -> dict[str, JsonValue]:
    return requested.model_dump(mode="json", exclude_none=True) if requested else {}


def crdb_settings_on_cluster(
    *, settings: DatabaseDefaultsSettings, cluster: ConfiguredCluster, requested_values: dict[str, JsonValue]
) -> CrdbCreationSettings:
    try:
        return CrdbCreationSettings.model_validate(
            obj={
                **settings.active_active.crdb.model_dump(),
                **cluster.crdb_overrides.model_dump(exclude_none=True),
                **requested_values,
            }
        )
    except ValidationError as error:
        raise invalid_crdb_settings_error(cluster=cluster, error=error) from error


def invalid_crdb_settings_error(*, cluster: ConfiguredCluster, error: ValidationError) -> ConfigurationError:
    return ConfigurationError(
        message=f"the request together with the database_defaults.active_active.crdb values of cluster "
        f"{cluster.fqdn} is not valid: {issues_text(error=error)}"
    )


def with_persistence_settings_of_its_mode(
    *, values: dict[str, JsonValue], persistence_values: dict[str, dict[str, JsonValue]]
) -> dict[str, JsonValue]:
    mode: str = str(values.get(DATA_PERSISTENCE_FIELD, ""))
    of_this_mode: dict[str, JsonValue] = {
        field: value for field, value in values.items() if applies_to_persistence(field=field, mode=mode)
    }
    mode_defaults: dict[str, JsonValue] = persistence_values.get(mode, {})
    return {**mode_defaults, **of_this_mode}


def persistence_settings_of_its_mode(*, values: dict[str, JsonValue]) -> dict[str, JsonValue]:
    mode: JsonValue = values.get(DATA_PERSISTENCE_FIELD)
    return {
        field: values[field]
        for field, mode_of_field in PERSISTENCE_MODE_BY_FIELD.items()
        if mode_of_field == mode and field in values
    }


def applies_to_persistence(*, field: str, mode: JsonValue) -> bool:
    if field not in PERSISTENCE_MODE_BY_FIELD:
        return True
    return PERSISTENCE_MODE_BY_FIELD[field] == mode
