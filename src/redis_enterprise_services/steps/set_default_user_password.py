import logging
from typing import override

from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput, UpdateDatabaseStep

logger: logging.Logger = logging.getLogger(name=__name__)


class SetDefaultUserPasswordStep(UpdateDatabaseStep):
    @override
    def find_outcome(
        self,
        *,
        step_input: UpdateDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
        keep_result_if_none_kept: KeepResult[DatabaseFieldsSnapshot],
    ) -> DatabaseFieldsSnapshot | None:
        if kept_result and kept_result.values == step_input.values:
            logger.info(msg=f"database {step_input.uid} showed this password before, so it is sent again")
            return None
        return super().find_outcome(
            step_input=step_input,
            kept_result=kept_result,
            keep_result_if_none_kept=keep_result_if_none_kept,
        )

    @override
    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        current: DatabaseFieldsSnapshot = self._read_fields(
            cluster=step_input.cluster, uid=step_input.uid, field_names=result.values.set_fields()
        )
        if current.values == result.values:
            logger.info(msg=f"database {step_input.uid} already shows its old password")
            return
        logger.info(msg=f"restoring the default user's password of database {step_input.uid}")
        self._apply_values(
            cluster=step_input.cluster,
            uid=step_input.uid,
            values=result.values,
            cluster_state_id=current.cluster_state_id,
        )
