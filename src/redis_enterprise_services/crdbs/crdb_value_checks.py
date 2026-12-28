from operator import is_none

from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.crdbs import (
    CAUSAL_CONSISTENCY_FIELD,
    ENCRYPTION_FIELD,
    INSTANCE_COMPRESSION_FIELD,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, ValuesNotHeldError


def raise_if_crdb_differs(
    *,
    guid: str,
    crdb: Crdb,
    expected_config: CrdbDatabaseConfig,
    expected_settings: CrdbCreationSettings,
) -> None:
    differing: list[str] = config_fields_not_holding(
        stored=crdb.default_db_config, expected=expected_config
    ) + sync_settings_not_holding(crdb=crdb, expected=expected_settings)
    if differing:
        raise ValuesNotHeldError(message=f"CRDB {guid} does not hold what was sent for {differing}")


def returned_setting[TValue](*, crdb: Crdb, name: str, value: TValue | None) -> TValue:
    if is_none(value):
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} came back without {name}")
    return value


def config_fields_not_holding(*, stored: CrdbDatabaseConfig, expected: CrdbDatabaseConfig) -> list[str]:
    held: CrdbDatabaseConfig = stored.without_system_tag_marks()
    sent: CrdbDatabaseConfig = expected.without_system_tag_marks()
    return [name for name in sent.filled_field_names() if getattr(held, name) != getattr(sent, name)]


def sync_settings_not_holding(*, crdb: Crdb, expected: CrdbCreationSettings) -> list[str]:
    return crdb_settings_not_holding(crdb=crdb, expected=expected) + compressions_not_holding(
        crdb=crdb, expected_compression=expected.compression
    )


def crdb_settings_not_holding(*, crdb: Crdb, expected: CrdbCreationSettings) -> list[str]:
    held_and_expected: tuple[tuple[str, bool | None, bool], ...] = (
        (CAUSAL_CONSISTENCY_FIELD, crdb.causal_consistency, expected.causal_consistency),
        (ENCRYPTION_FIELD, crdb.encryption, expected.encryption),
    )
    return [name for name, held, sent in held_and_expected if held != sent]


def compressions_not_holding(*, crdb: Crdb, expected_compression: int) -> list[str]:
    return [
        instance_compression_field(instance_id=instance.id)
        for instance in crdb.instances
        if instance.compression != expected_compression
    ]


def instance_compression_field(*, instance_id: int) -> str:
    return INSTANCE_COMPRESSION_FIELD.format(id=instance_id)
