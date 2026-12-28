from redis_enterprise_services.consts.databases import IRREVERSIBLE_DATABASE_FIELDS
from redis_enterprise_services.crdbs.crdb_settings import CrdbSettings
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.planning.keys import IRREVERSIBLE_SETTINGS_STEP_KEY, SETTINGS_STEP_KEY
from redis_enterprise_services.planning.update.placed_crdb import PlacedCrdb


class CrdbSettingsUpdate(PlacedCrdb):
    settings: CrdbSettings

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


def changing_step_keys(*, update: CrdbSettingsUpdate) -> list[str]:
    settings_keys: list[str] = [] if update.reversible_settings.is_empty else [SETTINGS_STEP_KEY]
    shards_keys: list[str] = [IRREVERSIBLE_SETTINGS_STEP_KEY] if update.new_shards_count else []
    return [*settings_keys, *shards_keys]
