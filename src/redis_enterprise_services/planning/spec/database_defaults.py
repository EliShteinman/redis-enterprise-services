import logging

from pydantic import ValidationError

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    CrdbCreationSettings,
    DatabaseDefaultsSettings,
    DatabaseKindDefaults,
    PersistenceValues,
)
from redis_enterprise_services.databases.new_database import PERSISTENCE_MODE_BY_FIELD, NewDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues, DataPersistence
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_level_values import checked_level_values
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec
from redis_enterprise_services.planning.spec.sharding_resolution import (
    layered_database_values,
    with_sharding_completed,
)
from redis_enterprise_services.planning.spec.validation_issues import issues_text

logger: logging.Logger = logging.getLogger(name=__name__)


class DatabaseDefaults:
    def __init__(self, *, settings: DatabaseDefaultsSettings) -> None:
        self._settings: DatabaseDefaultsSettings = settings

    def fill_in(
        self, *, cluster: ConfiguredCluster, requested: NewDatabase, kind: DatabaseKind
    ) -> NewDatabase:
        filled_values: DatabaseValues = filled_database_values(
            defaults=self._settings.of_kind(kind=kind),
            kind=kind,
            cluster=cluster,
            requested=requested_values(database=requested),
        )
        try:
            return NewDatabase(
                name=requested.name,
                memory_size=requested.memory_size,
                **filled_values.model_dump(exclude_none=True),
            )
        except ValidationError as error:
            raise invalid_filled_database_error(kind=kind, cluster=cluster, error=error) from error

    def fill_in_changes(
        self, *, cluster: ConfiguredCluster, changes: DatabaseChanges, kind: DatabaseKind
    ) -> DatabaseFields:
        requested: DatabaseFields = DatabaseFields.model_validate(obj=changes.model_dump())
        if not changes.data_persistence:
            return requested
        filled: DatabaseValues = filled_database_values(
            defaults=self._settings.of_kind(kind=kind),
            kind=kind,
            cluster=cluster,
            requested=requested_values(database=changes),
        )
        return requested.model_copy(
            update={"aof_policy": filled.aof_policy, "snapshot_policy": filled.snapshot_policy}
        )

    def crdb_settings(
        self, *, cluster: ConfiguredCluster, requested: CrdbSpec | None
    ) -> CrdbCreationSettings:
        configured: CrdbCreationSettings = self._settings.active_active.crdb.overridden_by(
            other=cluster.crdb_overrides
        )
        return configured.overridden_by(other=requested_crdb_values(crdb=requested))


def requested_crdb_values(*, crdb: CrdbSpec | None) -> CrdbValues:
    return CrdbValues.model_validate(obj=crdb.model_dump()) if crdb else CrdbValues()


def requested_values(*, database: NewDatabase | DatabaseChanges) -> DatabaseValues:
    return DatabaseValues.model_validate(obj=database.model_dump(include=set(DatabaseValues.model_fields)))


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
    requested: DatabaseValues,
) -> DatabaseValues:
    defaults_on_cluster: DatabaseValues = merged_default_values(defaults=defaults, kind=kind, cluster=cluster)
    logger.debug(msg=f"database_defaults.{kind} on cluster {cluster.fqdn}: {defaults_on_cluster}")
    completed: DatabaseValues = with_sharding_completed(
        values=layered_database_values(layers=[defaults_on_cluster, requested]),
        sharding_values=defaults.sharding_values,
    )
    return with_persistence_settings_of_its_mode(
        values=completed,
        persistence_values=defaults.persistence_values,
    )


def merged_default_values(
    *, defaults: DatabaseKindDefaults, kind: DatabaseKind, cluster: ConfiguredCluster
) -> DatabaseValues:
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


def override_values_on_cluster(*, cluster: ConfiguredCluster, kind: DatabaseKind) -> DatabaseValues:
    values: DatabaseValues = DatabaseValues()
    for level in override_levels_on_cluster(cluster=cluster, kind=kind):
        values = values.overridden_by(other=checked_level_values(level=level))
    return values


def with_persistence_settings_of_its_mode(
    *, values: DatabaseValues, persistence_values: PersistenceValues
) -> DatabaseValues:
    of_other_modes: list[str] = fields_of_other_persistence_modes(values=values, mode=values.data_persistence)
    of_this_mode: DatabaseValues = values.model_copy(update=dict.fromkeys(of_other_modes))
    mode_defaults: DatabaseValues = persistence_values.of_mode(mode=values.data_persistence or "")
    return mode_defaults.overridden_by(other=of_this_mode)


def fields_of_other_persistence_modes(*, values: DatabaseValues, mode: DataPersistence | None) -> list[str]:
    return [
        field for field in values.filled_field_names() if not applies_to_persistence(field=field, mode=mode)
    ]


def applies_to_persistence(*, field: str, mode: str | None) -> bool:
    return field not in PERSISTENCE_MODE_BY_FIELD or PERSISTENCE_MODE_BY_FIELD[field] == mode
