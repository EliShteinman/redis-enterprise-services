from collections.abc import Iterable
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.consts.crdbs import (
    CAUSAL_CONSISTENCY_FIELD,
    COMPRESSION_FIELD,
    LOCAL_CAUSAL_CONSISTENCY_FIELD,
)
from redis_enterprise_services.databases.new_database import SHARD_KEY_REGEX_FIELD, SHARDING_FIELD
from redis_enterprise_services.databases.value_comparison import canonical_json
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.exceptions.base import DivergedField, SiteValue
from redis_enterprise_services.exceptions.planning import SitesDivergedError
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_defaults import (
    DATA_PERSISTENCE_FIELD,
    applies_to_persistence,
)

VERSION_FIELD: str = "version"
FIELDS_THE_CLUSTER_NORMALIZES: frozenset[str] = frozenset({VERSION_FIELD})
COMPARED_DATABASE_FIELDS: tuple[str, ...] = (
    *DatabaseChanges.model_fields,
    VERSION_FIELD,
    SHARDING_FIELD,
    SHARD_KEY_REGEX_FIELD,
)
LOCAL_FIELDS: tuple[str, ...] = (*COMPARED_DATABASE_FIELDS, LOCAL_CAUSAL_CONSISTENCY_FIELD)


class SiteSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster_url: str
    instance_id: int
    values: dict[str, JsonValue]


def ensure_sites_hold_the_stored_settings(
    *, database_name: str, crdb: Crdb, sites: list[SiteSettings]
) -> None:
    diverged: list[DivergedField] = diverged_fields(crdb=crdb, sites=sites)
    if diverged:
        raise SitesDivergedError(
            message=f"the sites of Active-Active {database_name} do not all hold its stored settings: "
            f"{[item.field for item in diverged]}",
            diverged_fields=diverged,
        )


def diverged_fields(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    return [
        *diverged_database_fields(crdb=crdb, sites=sites),
        *diverged_causal_consistency(crdb=crdb, sites=sites),
        *diverged_compression(crdb=crdb, sites=sites),
    ]


def diverged_database_fields(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    return [
        field_on_sites(name=name, local_name=name, stored=crdb.default_db_config.get(name), sites=sites)
        for name in COMPARED_DATABASE_FIELDS
        if is_in_effect(name=name, sites=sites)
        and (
            is_overridden(name=name, crdb=crdb)
            or not is_one_value(
                values=[*stored_values(name=name, crdb=crdb), *local_values(name=name, sites=sites)]
            )
        )
    ]


def is_in_effect(*, name: str, sites: list[SiteSettings]) -> bool:
    return all(
        applies_to_persistence(field=name, mode=site.values.get(DATA_PERSISTENCE_FIELD)) for site in sites
    )


def is_overridden(*, name: str, crdb: Crdb) -> bool:
    return any(name in instance.db_config for instance in crdb.instances)


def stored_values(*, name: str, crdb: Crdb) -> list[JsonValue]:
    if name in FIELDS_THE_CLUSTER_NORMALIZES or name not in crdb.default_db_config:
        return []
    return [crdb.default_db_config[name]]


def local_values(*, name: str, sites: list[SiteSettings]) -> list[JsonValue]:
    return [site.values.get(name) for site in sites]


def is_one_value(*, values: Iterable[JsonValue]) -> bool:
    return len({canonical_json(value) for value in values}) == 1


def diverged_causal_consistency(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    local: list[JsonValue] = local_values(name=LOCAL_CAUSAL_CONSISTENCY_FIELD, sites=sites)
    if is_one_value(values=[crdb.causal_consistency, *local]):
        return []
    return [
        field_on_sites(
            name=CAUSAL_CONSISTENCY_FIELD,
            local_name=LOCAL_CAUSAL_CONSISTENCY_FIELD,
            stored=crdb.causal_consistency,
            sites=sites,
        )
    ]


def diverged_compression(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    compression_by_instance: dict[int, JsonValue] = {
        instance.id: instance.compression for instance in crdb.instances
    }
    if is_one_value(values=compression_by_instance.values()):
        return []
    return [
        DivergedField(
            field=COMPRESSION_FIELD,
            stored=None,
            sites=[
                SiteValue(cluster_url=site.cluster_url, value=compression_by_instance[site.instance_id])
                for site in sites
            ],
        )
    ]


def field_on_sites(
    *, name: str, local_name: str, stored: JsonValue, sites: list[SiteSettings]
) -> DivergedField:
    return DivergedField(
        field=name,
        stored=stored,
        sites=[SiteValue(cluster_url=site.cluster_url, value=site.values.get(local_name)) for site in sites],
    )
