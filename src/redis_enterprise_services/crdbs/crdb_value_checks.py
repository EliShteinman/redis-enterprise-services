from operator import is_none, is_not_none

from pydantic import JsonValue

from redis_enterprise_services.consts.crdbs import (
    CAUSAL_CONSISTENCY_FIELD,
    CRDB_CLUSTER_ADDED_ITEM_FIELDS,
    ENCRYPTION_FIELD,
    INSTANCE_COMPRESSION_FIELD,
)
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.databases.value_comparison import fields_not_holding
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError, ValuesNotHeldError
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.resources.cluster_object_body import without_fields


def raise_if_crdb_differs(
    *,
    guid: str,
    crdb: Crdb,
    stored_config: dict[str, JsonValue],
    expected_config: dict[str, JsonValue] | None,
    expected_settings: CrdbValues | None,
) -> None:
    differing: list[str] = unmet_expectations(
        crdb=crdb,
        stored_config=stored_config,
        expected_config=expected_config,
        expected_settings=expected_settings,
    )
    if differing:
        raise ValuesNotHeldError(message=f"CRDB {guid} does not hold what was sent for {differing}")


def unmet_expectations(
    *,
    crdb: Crdb,
    stored_config: dict[str, JsonValue],
    expected_config: dict[str, JsonValue] | None,
    expected_settings: CrdbValues | None,
) -> list[str]:
    found: list[str] = []
    if expected_config:
        found += config_fields_not_holding(stored=stored_config, expected=expected_config)
    if expected_settings:
        found += sync_settings_not_holding(crdb=crdb, expected=expected_settings)
    return found


def raise_if_crdb_settings_are_missing(*, crdb: Crdb) -> None:
    held: list[tuple[str, object]] = [
        (CAUSAL_CONSISTENCY_FIELD, crdb.causal_consistency),
        (ENCRYPTION_FIELD, crdb.encryption),
        *(
            (instance_compression_field(instance_id=instance.id), instance.compression)
            for instance in crdb.instances
        ),
    ]
    missing: list[str] = [name for name, value in held if is_none(value)]
    if missing:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} came back without {missing}")


def config_fields_not_holding(*, stored: dict[str, JsonValue], expected: dict[str, JsonValue]) -> list[str]:
    return fields_not_holding(
        current=comparable_config(config=stored),
        expected=comparable_config(config=without_fields(fields=expected, names=DATABASE_API.secret_fields)),
    )


def comparable_config(*, config: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {
        name: without_item_fields(value=value, names=CRDB_CLUSTER_ADDED_ITEM_FIELDS)
        for name, value in config.items()
    }


def without_item_fields(*, value: JsonValue, names: frozenset[str]) -> JsonValue:
    if not isinstance(value, list):
        return value
    return [without_keys(item=item, names=names) for item in value]


def without_keys(*, item: JsonValue, names: frozenset[str]) -> JsonValue:
    if not isinstance(item, dict):
        return item
    return {key: field for key, field in item.items() if key not in names}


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
