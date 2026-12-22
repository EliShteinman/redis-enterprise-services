from operator import is_none
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbCompressionChange, CrdbSettingsChange
from redis_enterprise_services.exceptions.cluster import UnrestorableFieldsError
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_settings import DatabaseSettings


class CrdbSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    database: DatabaseSettings = DatabaseSettings()
    crdb: CrdbValues = CrdbValues()

    @property
    def is_empty(self) -> bool:
        return self == CrdbSettings()


def settings_change(*, settings: CrdbSettings, instance_ids: list[int]) -> CrdbSettingsChange:
    return CrdbSettingsChange(
        default_db_config=None if settings.database == DatabaseSettings() else settings.database,
        causal_consistency=settings.crdb.causal_consistency,
        encryption=settings.crdb.encryption,
        instances=compression_changes(compression=settings.crdb.compression, instance_ids=instance_ids),
    )


def compression_changes(
    *, compression: int | None, instance_ids: list[int]
) -> list[CrdbCompressionChange] | None:
    if is_none(compression):
        return None
    return [CrdbCompressionChange(id=instance_id, compression=compression) for instance_id in instance_ids]


def held_settings(*, crdb: Crdb, local: DatabaseSettings, wanted: CrdbSettings) -> CrdbSettings:
    stored: DatabaseSettings = DatabaseSettings.model_validate(obj=crdb.default_db_config)
    return CrdbSettings(
        database=only_fields_set_in(settings=stored.completed_by(other=local), other=wanted.database),
        crdb=only_fields_set_in(settings=stored_crdb_values(crdb=crdb), other=wanted.crdb),
    )


def stored_crdb_values(*, crdb: Crdb) -> CrdbValues:
    return CrdbValues(
        causal_consistency=crdb.causal_consistency,
        encryption=crdb.encryption,
        compression=compression_shared_by_every_instance(crdb=crdb),
    )


def compression_shared_by_every_instance(*, crdb: Crdb) -> int | None:
    match list({instance.compression for instance in crdb.instances}):
        case [shared_compression]:
            return shared_compression
        case _:
            return None


def only_fields_set_in[TSettings: BaseModel](*, settings: TSettings, other: TSettings) -> TSettings:
    return type(settings).model_validate(obj=settings.model_dump(include=set_fields(settings=other)))


def set_fields(*, settings: BaseModel) -> set[str]:
    return set(settings.model_dump(exclude_none=True))


def raise_if_unrestorable(*, guid: str, held: CrdbSettings, wanted: CrdbSettings) -> None:
    unrestorable: set[str] = (set_fields(settings=wanted.database) - set_fields(settings=held.database)) | (
        set_fields(settings=wanted.crdb) - set_fields(settings=held.crdb)
    )
    if unrestorable:
        raise UnrestorableFieldsError(
            message=f"CRDB {guid} has no single value of {sorted(unrestorable)}, so an undo could not put "
            "them back"
        )
