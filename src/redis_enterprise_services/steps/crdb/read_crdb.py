import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.consts.crdbs import CRDB_CLUSTER_ADDED_ITEM_FIELDS
from redis_enterprise_services.consts.databases import ORDER_INSENSITIVE_DATABASE_FIELDS
from redis_enterprise_services.consts.resource_apis import DATABASE_API
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.resources.cluster_object_body import without_fields
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
from redis_enterprise_services.steps.same_values import fields_not_holding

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
    def __init__(
        self,
        *,
        crdbs: CrdbRepositories,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._crdbs: CrdbRepositories = crdbs
        self._clusters: ClusterResourcesOpener = clusters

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
        crdb: Crdb = self._crdbs.on(
            connection=self._clusters.open(address=step_input.coordinator).connection
        ).read(guid=step_input.guid)
        stored: dict[str, JsonValue] = without_fields(
            fields=crdb.default_db_config, names=DATABASE_API.secret_fields
        )
        raise_if_differing(
            guid=step_input.guid,
            differing=unmet_expectations(crdb=crdb, stored=stored, step_input=step_input),
        )
        return snapshot_of(crdb=crdb, stored_config=stored)


def unmet_expectations(*, crdb: Crdb, stored: dict[str, JsonValue], step_input: ReadCrdbInput) -> list[str]:
    found: list[str] = []
    if step_input.expected_config is not None:
        found += config_fields_not_holding(stored=stored, expected=step_input.expected_config)
    if step_input.expected_settings is not None:
        found += sync_settings_not_holding(crdb=crdb, expected=step_input.expected_settings)
    return found


def config_fields_not_holding(*, stored: dict[str, JsonValue], expected: dict[str, JsonValue]) -> list[str]:
    return fields_not_holding(
        current=comparable(config=stored),
        expected=comparable(config=without_fields(fields=expected, names=DATABASE_API.secret_fields)),
        order_insensitive_fields=ORDER_INSENSITIVE_DATABASE_FIELDS,
    )


def comparable(*, config: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {
        name: without_item_fields(value=value, names=CRDB_CLUSTER_ADDED_ITEM_FIELDS)
        for name, value in config.items()
    }


def without_item_fields(*, value: JsonValue, names: frozenset[str]) -> JsonValue:
    if not isinstance(value, list):
        return value
    return [
        {key: field for key, field in item.items() if key not in names} if isinstance(item, dict) else item
        for item in value
    ]


def raise_if_differing(*, guid: str, differing: list[str]) -> None:
    if differing:
        raise IncompleteClusterObjectError(message=f"CRDB {guid} does not hold what was sent for {differing}")


def snapshot_of(*, crdb: Crdb, stored_config: dict[str, JsonValue]) -> CrdbConfigSnapshot:
    raise_if_settings_are_missing(crdb=crdb)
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


def raise_if_settings_are_missing(*, crdb: Crdb) -> None:
    held: list[tuple[str, object]] = [
        ("causal_consistency", crdb.causal_consistency),
        ("encryption", crdb.encryption),
        *((f"instances[{instance.id}].compression", instance.compression) for instance in crdb.instances),
    ]
    missing: list[str] = [name for name, value in held if value is None]
    if missing:
        raise IncompleteClusterObjectError(message=f"CRDB {crdb.guid} came back without {missing}")


def sync_settings_not_holding(*, crdb: Crdb, expected: CrdbCreationSettings) -> list[str]:
    held_and_expected: tuple[tuple[str, bool | None, bool], ...] = (
        ("causal_consistency", crdb.causal_consistency, expected.causal_consistency),
        ("encryption", crdb.encryption, expected.encryption),
    )
    differing: list[str] = [name for name, held, sent in held_and_expected if held != sent]
    return differing + [
        f"instances[{instance.id}].compression"
        for instance in crdb.instances
        if instance.compression != expected.compression
    ]
