import logging

from pydantic import JsonValue

from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.databases.new_database import PERSISTENCE_MODE_BY_FIELD, NewDatabase
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.spec.database_level_values import (
    checked_level_values,
    explicit_values,
    explicit_values_by_mode,
)
from redis_enterprise_services.planning.spec.sharding_resolution import (
    layered_database_values,
    with_sharding_completed,
)

logger: logging.Logger = logging.getLogger(name=__name__)

DATA_PERSISTENCE_FIELD: str = "data_persistence"


class DatabaseDefaults:
    def __init__(self, *, settings: DatabaseDefaultsSettings) -> None:
        self._settings: DatabaseDefaultsSettings = settings

    def fill_in(self, *, cluster: ConfiguredCluster, requested: NewDatabase) -> NewDatabase:
        return NewDatabase.model_validate(
            obj=filled_database_values(
                settings=self._settings, cluster=cluster, requested=requested.model_dump(exclude_none=True)
            )
        )


def filled_database_values(
    *, settings: DatabaseDefaultsSettings, cluster: ConfiguredCluster, requested: dict[str, JsonValue]
) -> dict[str, JsonValue]:
    defaults: dict[str, JsonValue] = merged_default_values(settings=settings, cluster=cluster)
    logger.debug(msg=f"database_defaults on cluster {cluster.fqdn}: {defaults}")
    completed: dict[str, JsonValue] = with_sharding_completed(
        values=layered_database_values(layers=[defaults, requested]),
        sharding_values=explicit_values(values=settings.sharding_values),
    )
    return with_persistence_settings_of_its_mode(
        values=completed,
        persistence_values=explicit_values_by_mode(values_by_mode=settings.persistence_values),
    )


def merged_default_values(
    *, settings: DatabaseDefaultsSettings, cluster: ConfiguredCluster
) -> dict[str, JsonValue]:
    return layered_database_values(
        layers=[
            checked_level_values(level=level)
            for level in [settings.database, *cluster.database_override_levels]
        ]
    )


def override_values_on_cluster(*, cluster: ConfiguredCluster) -> dict[str, JsonValue]:
    return {
        name: value
        for level in cluster.database_override_levels
        for name, value in checked_level_values(level=level).items()
    }


def with_persistence_settings_of_its_mode(
    *, values: dict[str, JsonValue], persistence_values: dict[str, dict[str, JsonValue]]
) -> dict[str, JsonValue]:
    mode: str = str(values.get(DATA_PERSISTENCE_FIELD, ""))
    of_this_mode: dict[str, JsonValue] = {
        field: value for field, value in values.items() if applies_to_persistence(field=field, mode=mode)
    }
    mode_defaults: dict[str, JsonValue] = persistence_values.get(mode, {})
    return {**mode_defaults, **of_this_mode}


def applies_to_persistence(*, field: str, mode: JsonValue) -> bool:
    if field not in PERSISTENCE_MODE_BY_FIELD:
        return True
    return PERSISTENCE_MODE_BY_FIELD[field] == mode
