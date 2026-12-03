import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.held_permission import (
    ReadPermission,
    WantedPermission,
    held_as_wanted,
)
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class ReadPermissionsInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    wanted: list[WantedPermission]


class PermissionsSnapshot(BaseModel):
    permissions: list[ReadPermission]


class ReadPermissionsStep(SagaStep[ReadPermissionsInput, PermissionsSnapshot]):
    def __init__(self, *, reader: PermissionReader) -> None:
        self._reader: PermissionReader = reader

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(
        self, *, step_input: ReadPermissionsInput, keep_result: KeepResult[PermissionsSnapshot]
    ) -> None:
        keep_result(result=self._checked_permissions(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: ReadPermissionsInput,
        kept_result: PermissionsSnapshot | None,
        keep_result_if_none_kept: KeepResult[PermissionsSnapshot],
    ) -> PermissionsSnapshot | None:
        return kept_result or self._checked_permissions(step_input=step_input)

    def compensate(self, *, step_input: ReadPermissionsInput, result: PermissionsSnapshot) -> None:
        logger.info(msg=f"nothing to undo for the read of {len(result.permissions)} permissions")

    def _checked_permissions(self, *, step_input: ReadPermissionsInput) -> PermissionsSnapshot:
        return PermissionsSnapshot(
            permissions=[
                held_as_wanted(wanted=wanted, read=self._reader.read(address=step_input.cluster, uids=wanted))
                for wanted in step_input.wanted
            ]
        )
