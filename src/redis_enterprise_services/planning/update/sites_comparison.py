from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.consts.crdbs import CAUSAL_CONSISTENCY_FIELD, COMPRESSION_FIELD
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.dtos.cluster.crdb_site_database import CrdbSiteDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.exceptions.base import DivergedField, SiteValue
from redis_enterprise_services.exceptions.planning import SitesDivergedError
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.models.json_value import json_value_of
from redis_enterprise_services.planning.spec.database_defaults import applies_to_persistence

COMPARED_FIELDS: tuple[str, ...] = ("memory_size", *DatabaseValues.model_fields)
FIELDS_THE_CLUSTER_NORMALIZES: frozenset[str] = frozenset({"version"})


class SiteSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster_url: str
    instance_id: int
    database: CrdbSiteDatabase

    def showing(self, *, value: JsonValue) -> SiteValue:
        return SiteValue(cluster_url=self.cluster_url, value=value)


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
        DivergedField(
            field=field,
            stored=json_value_of(model=crdb.default_db_config, field=field),
            sites=[site.showing(value=json_value_of(model=site.database, field=field)) for site in sites],
        )
        for field in COMPARED_FIELDS
        if is_in_effect(field=field, sites=sites)
        and (
            is_overridden(field=field, crdb=crdb)
            or not is_held_everywhere(field=field, stored=crdb.default_db_config, sites=sites)
        )
    ]


def is_overridden(*, field: str, crdb: Crdb) -> bool:
    return any(field in instance.db_config.filled_field_names() for instance in crdb.instances)


def is_in_effect(*, field: str, sites: list[SiteSettings]) -> bool:
    return all(applies_to_persistence(field=field, mode=site.database.data_persistence) for site in sites)


def is_held_everywhere(*, field: str, stored: DatabaseFields, sites: list[SiteSettings]) -> bool:
    on_sites: list[JsonValue] = [json_value_of(model=site.database, field=field) for site in sites]
    stored_value: JsonValue = json_value_of(model=stored, field=field)
    if field in FIELDS_THE_CLUSTER_NORMALIZES or is_none(stored_value):
        return is_one_value(values=on_sites)
    return is_one_value(values=[stored_value, *on_sites])


def is_one_value(*, values: list[JsonValue]) -> bool:
    return all(value == values[0] for value in values)


def diverged_causal_consistency(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    on_sites: list[SiteValue] = [site.showing(value=site.database.crdt_causal_consistency) for site in sites]
    if is_one_value(values=[crdb.causal_consistency, *(site.value for site in on_sites)]):
        return []
    return [DivergedField(field=CAUSAL_CONSISTENCY_FIELD, stored=crdb.causal_consistency, sites=on_sites)]


def diverged_compression(*, crdb: Crdb, sites: list[SiteSettings]) -> list[DivergedField]:
    if is_one_value(values=[instance.compression for instance in crdb.instances]):
        return []
    return [
        DivergedField(
            field=COMPRESSION_FIELD,
            stored=None,
            sites=[
                site.showing(value=instance.compression)
                for site in sites
                for instance in crdb.instances
                if instance.id == site.instance_id
            ],
        )
    ]
