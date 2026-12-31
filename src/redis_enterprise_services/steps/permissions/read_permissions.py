from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.steps.permissions_snapshot import PermissionsSnapshot
from redis_enterprise_services.resources.held_permission import WantedPermission, held_as_wanted
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.steps.read_only_step import ReadOnlyStep


class ReadPermissionsInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    wanted: list[WantedPermission]


class ReadPermissionsStep(ReadOnlyStep[ReadPermissionsInput, PermissionsSnapshot]):
    def __init__(self, *, reader: PermissionReader) -> None:
        self._reader: PermissionReader = reader

    def read(self, *, step_input: ReadPermissionsInput) -> PermissionsSnapshot:
        return PermissionsSnapshot(
            permissions=[
                held_as_wanted(wanted=wanted, read=self._reader.read(address=step_input.cluster, uids=wanted))
                for wanted in step_input.wanted
            ]
        )
