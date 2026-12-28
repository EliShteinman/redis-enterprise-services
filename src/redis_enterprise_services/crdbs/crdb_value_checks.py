from operator import is_none, is_not_none

from redis_enterprise_services.consts.crdbs import (
    CAUSAL_CONSISTENCY_FIELD,
    ENCRYPTION_FIELD,
    INSTANCE_COMPRESSION_FIELD,
)
from redis_enterprise_services.databases.value_comparison import fields_not_holding
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, ValuesNotHeldError
from redis_enterprise_services.models.crdb_values import CrdbValues


def raise_if_crdb_differs(
    *,
    guid: str,
    crdb: Crdb,
    expected_config: CrdbDatabaseConfig | None,
    expected_settings: CrdbValues | None,
) -> None:
    differing: list[str] = unmet_expectations(
        crdb=crdb, expected_config=expected_config, expected_settings=expected_settings
    )
    if differing:
        raise ValuesNotHeldError(message=f"CRDB {guid} does not hold what was sent for {differing}")


def unmet_expectations(
    *, crdb: Crdb, expected_config: CrdbDatabaseConfig | None, expected_settings: CrdbValues | None
) -> list[str]:
    found: list[str] = []
    if expected_config:
        found += config_fields_not_holding(stored=crdb.default_db_config, expected=expected_config)
    if expected_settings:
        found += sync_settings_not_holding(crdb=crdb, expected=expected_settings)
    return found


def returned_setting[TValue](*, crdb: Crdb, name: str, value: TValue | None) -> TValue:
    if is_none(value):
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} came back without {name}")
    return value


def config_fields_not_holding(*, stored: CrdbDatabaseConfig, expected: CrdbDatabaseConfig) -> list[str]:
    return fields_not_holding(
        current=stored.without_system_tag_marks(), expected=expected.without_system_tag_marks()
    )


def sync_settings_not_holding(*, crdb: Crdb, expected: CrdbValues) -> list[str]:
    return crdb_settings_not_holding(crdb=crdb, expected=expected) + compressions_not_holding(
        crdb=crdb, expected_compression=expected.compression
    )


def crdb_settings_not_holding(*, crdb: Crdb, expected: CrdbValues) -> list[str]:
    held_and_expected: tuple[tuple[str, bool | None, bool | None], ...] = (
        (CAUSAL_CONSISTENCY_FIELD, crdb.causal_consistency, expected.causal_consistency),
        (ENCRYPTION_FIELD, crdb.encryption, expected.encryption),
    )
    return [name for name, held, sent in held_and_expected if is_not_none(sent) and held != sent]


def compressions_not_holding(*, crdb: Crdb, expected_compression: int | None) -> list[str]:
    if is_none(expected_compression):
        return []
    return [
        instance_compression_field(instance_id=instance.id)
        for instance in crdb.instances
        if instance.compression != expected_compression
    ]


def instance_compression_field(*, instance_id: int) -> str:
    return INSTANCE_COMPRESSION_FIELD.format(id=instance_id)
