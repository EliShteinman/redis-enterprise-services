from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.crdbs import CAUSAL_CONSISTENCY_FIELD, ENCRYPTION_FIELD
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_value_checks import (
    instance_compression_field,
    raise_if_crdb_differs,
    returned_setting,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.dtos.cluster.crdb_database_config import CrdbDatabaseConfig
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.steps.read_only_step import ReadOnlyStep


class ReadCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    expected_config: CrdbDatabaseConfig | None = None
    expected_settings: CrdbValues | None = None


class ReadCrdbStep(ReadOnlyStep[ReadCrdbInput, CrdbConfigSnapshot]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs

    def read(self, *, step_input: ReadCrdbInput) -> CrdbConfigSnapshot:
        crdb: Crdb = self._crdbs.open(address=step_input.coordinator).read(guid=step_input.guid)
        raise_if_crdb_differs(
            guid=step_input.guid,
            crdb=crdb,
            expected_config=step_input.expected_config,
            expected_settings=step_input.expected_settings,
        )
        return snapshot_of(crdb=crdb)


class ReadCrdbAfterPivotStep(ReadCrdbStep):
    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE


def snapshot_of(*, crdb: Crdb) -> CrdbConfigSnapshot:
    return CrdbConfigSnapshot(
        default_db_config=crdb.default_db_config.without_password(),
        causal_consistency=returned_setting(
            crdb=crdb, name=CAUSAL_CONSISTENCY_FIELD, value=crdb.causal_consistency
        ),
        encryption=returned_setting(crdb=crdb, name=ENCRYPTION_FIELD, value=crdb.encryption),
        featureset_version=crdb.featureset_version,
        protocol_version=crdb.protocol_version,
        instances=[instance_settings_of(crdb=crdb, instance=instance) for instance in crdb.instances],
    )


def instance_settings_of(*, crdb: Crdb, instance: CrdbInstance) -> CrdbInstanceSettings:
    return CrdbInstanceSettings(
        cluster_url=instance.cluster.url,
        id=instance.id,
        compression=returned_setting(
            crdb=crdb,
            name=instance_compression_field(instance_id=instance.id),
            value=instance.compression,
        ),
    )
