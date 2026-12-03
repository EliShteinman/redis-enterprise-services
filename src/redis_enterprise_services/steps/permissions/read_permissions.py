import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError
from redis_enterprise_services.resources.permission_reader import (
    ClusterPermission,
    PermissionReader,
    PermissionUids,
)
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class WantedPermission(PermissionUids):
    acl_rule: str | None


class ReadPermissionsInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    wanted: list[WantedPermission]


class ReadPermission(BaseModel):
    user_uid: int
    user_name: str
    role_uid: int
    role_name: str
    acl_uid: int
    acl_rule: str


class PermissionsSnapshot(BaseModel):
    permissions: list[ReadPermission]


class ReadPermissionsStep(SagaStep[ReadPermissionsInput, PermissionsSnapshot]):
    def __init__(self, *, reader: PermissionReader, clusters: ClusterResourcesOpener) -> None:
        self._reader: PermissionReader = reader
        self._clusters: ClusterResourcesOpener = clusters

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
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        return PermissionsSnapshot(
            permissions=[
                checked(wanted=wanted, read=self._reader.read(connection=cluster.connection, uids=wanted))
                for wanted in step_input.wanted
            ]
        )


def checked(*, wanted: WantedPermission, read: ClusterPermission) -> ReadPermission:
    if wanted.acl_rule is not None and read.acl_rule != wanted.acl_rule:
        raise IncompleteClusterObjectError(message=f"ACL {read.acl_uid} does not hold the rule that was set")
    if wanted.role_uid not in read.user_role_uids:
        raise IncompleteClusterObjectError(
            message=f"user {read.user_name} does not hold its role {read.role_uid}"
        )
    return ReadPermission.model_validate(obj=read.model_dump(exclude={"user_role_uids"}))
