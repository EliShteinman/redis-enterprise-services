import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_value_checks import (
    raise_if_crdb_differs,
    raise_if_crdb_settings_are_missing,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.cluster_object_body import without_fields
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadCrdbInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    guid: str
    expected_config: dict[str, JsonValue] | None = None
    expected_settings: CrdbCreationSettings | None = None


class CrdbInstanceSettings(BaseModel):
    cluster_url: str
    id: int
    compression: int


class CrdbConfigSnapshot(BaseModel):
    default_db_config: dict[str, JsonValue]
    causal_consistency: bool
    encryption: bool
    featureset_version: int | None = None
    protocol_version: int | None = None
    instances: list[CrdbInstanceSettings] = Field(default_factory=list)


class ReadCrdbStep(SagaStep[ReadCrdbInput, CrdbConfigSnapshot]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: ReadCrdbInput, keep_result: KeepResult[CrdbConfigSnapshot]) -> None:
        keep_result(result=self._checked_config(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: ReadCrdbInput,
        kept_result: CrdbConfigSnapshot | None,
        keep_result_if_none_kept: KeepResult[CrdbConfigSnapshot],
    ) -> CrdbConfigSnapshot | None:
        if kept_result is not None:
            return kept_result
        snapshot: CrdbConfigSnapshot = self._checked_config(step_input=step_input)
        return snapshot

    def compensate(self, *, step_input: ReadCrdbInput, result: CrdbConfigSnapshot) -> None:
        logger.info(msg=f"nothing to undo for the read of CRDB {step_input.guid}")

    def _checked_config(self, *, step_input: ReadCrdbInput) -> CrdbConfigSnapshot:
        crdb: Crdb = self._crdbs.open(address=step_input.coordinator).read(guid=step_input.guid)
        stored: dict[str, JsonValue] = without_fields(
            fields=crdb.default_db_config, names=DATABASE_API.secret_fields
        )
        raise_if_crdb_differs(
            guid=step_input.guid,
            crdb=crdb,
            stored_config=stored,
            expected_config=step_input.expected_config,
            expected_settings=step_input.expected_settings,
        )
        return snapshot_of(crdb=crdb, stored_config=stored)


def snapshot_of(*, crdb: Crdb, stored_config: dict[str, JsonValue]) -> CrdbConfigSnapshot:
    raise_if_crdb_settings_are_missing(crdb=crdb)
    return CrdbConfigSnapshot.model_validate(
        obj={
            "default_db_config": stored_config,
            "causal_consistency": crdb.causal_consistency,
            "encryption": crdb.encryption,
            "featureset_version": crdb.featureset_version,
            "protocol_version": crdb.protocol_version,
            "instances": [
                {"cluster_url": instance.cluster.url, "id": instance.id, "compression": instance.compression}
                for instance in crdb.instances
            ],
        }
    )
