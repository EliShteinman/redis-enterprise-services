from redis_enterprise_services.consts.databases import IRREVERSIBLE_DATABASE_FIELDS
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import (
    IRREVERSIBLE_SETTINGS_STEP_KEY,
    SETTINGS_STEP_KEY,
    SITE_VALUES_STEP_KEY,
)
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.update.placed_crdb import PlacedCrdb


class CrdbSettingsUpdate(PlacedCrdb):
    settings: CrdbSettings
    values_set_on_every_site: DatabaseFields = DatabaseFields()

    @property
    def reversible_settings(self) -> CrdbSettings:
        return self.settings.model_copy(
            update={"database": self.settings.database.without(names=sorted(IRREVERSIBLE_DATABASE_FIELDS))}
        )

    @property
    def new_shards_count(self) -> int | None:
        return self.settings.database.shards_count

    @property
    def expected_config(self) -> CrdbDatabaseConfig:
        return CrdbDatabaseConfig.model_validate(obj=self.settings.database.model_dump())


def crdb_changes(*, update: CrdbSettingsUpdate) -> list[PlannedResource]:
    return [
        PlannedResource(
            step_key=step_key,
            cluster_url=update.sites.coordinator.cluster.api_url,
            resource_type=ClusterResourceKind.CRDB,
            name=update.tree.name,
            crdb_guid=update.tree.crdb_guid,
        )
        for step_key in changing_step_keys(update=update)
    ]


def database_changes_on_every_site(*, update: CrdbSettingsUpdate) -> list[PlannedResource]:
    if not update.values_set_on_every_site.filled_field_names():
        return []
    return [
        PlannedResource(
            step_key=placed.site.keys.of(step_key=SITE_VALUES_STEP_KEY),
            cluster_url=placed.site.cluster.api_url,
            resource_type=ClusterResourceKind.DATABASE,
            name=update.tree.name,
            uid=placed.tree.db_uid,
        )
        for placed in update.placed_sites
    ]


def changing_step_keys(*, update: CrdbSettingsUpdate) -> list[str]:
    settings_keys: list[str] = [] if update.reversible_settings.is_empty else [SETTINGS_STEP_KEY]
    shards_keys: list[str] = [IRREVERSIBLE_SETTINGS_STEP_KEY] if update.new_shards_count else []
    return [*settings_keys, *shards_keys]
