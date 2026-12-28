import logging
from typing import override

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_definite_refusal, is_server_failure
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.cluster import (
    ClusterRejectedRequestError,
    DatabaseActivationTimeoutError,
    SamePasswordUnconfirmedError,
    UnreadableClusterResponseError,
)
from redis_enterprise_services.exceptions.cluster_client import ClusterClientUnansweredError
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.update_database import UpdateDatabaseInput, UpdateDatabaseStep

logger: logging.Logger = logging.getLogger(name=__name__)


class SetDefaultUserPasswordStep(UpdateDatabaseStep):
    @override
    def execute(
        self, *, step_input: UpdateDatabaseInput, keep_result: KeepResult[DatabaseFieldsSnapshot]
    ) -> None:
        kept: list[DatabaseFieldsSnapshot] = []

        def keep_and_remember(*, result: DatabaseFieldsSnapshot) -> None:
            kept.append(result)
            keep_result(result=result)

        try:
            super().execute(step_input=step_input, keep_result=keep_and_remember)
        except RedisEnterpriseServicesError as error:
            already_shown: bool = any(before.values == step_input.values for before in kept)
            if not already_shown or not is_unanswered(error=error):
                raise
            raise SamePasswordUnconfirmedError(
                message=f"database {step_input.uid} already showed this password, so an unanswered change "
                f"to it is sent again: {error.coded_message()}",
                cluster=error.cluster,
            ) from error

    @override
    def _apply_values(
        self, *, cluster: ClusterAddress, uid: int, values: DatabaseFields, cluster_state_id: int
    ) -> None:
        try:
            super()._apply_values(cluster=cluster, uid=uid, values=values, cluster_state_id=cluster_state_id)
        except DatabaseActivationTimeoutError:
            logger.info(msg=f"database {uid} took its password, waiting for it once more")
            self._activation_waiter.wait_until_active(cluster=cluster, uid=uid)

    @override
    def find_outcome(
        self,
        *,
        step_input: UpdateDatabaseInput,
        kept_result: DatabaseFieldsSnapshot | None,
        keep_result_if_none_kept: KeepResult[DatabaseFieldsSnapshot],
    ) -> DatabaseFieldsSnapshot | None:
        if kept_result and kept_result.values == step_input.values:
            return None
        return super().find_outcome(
            step_input=step_input,
            kept_result=kept_result,
            keep_result_if_none_kept=keep_result_if_none_kept,
        )

    @override
    def compensate(self, *, step_input: UpdateDatabaseInput, result: DatabaseFieldsSnapshot) -> None:
        current: DatabaseFieldsSnapshot = self._read_fields(
            cluster=step_input.cluster, uid=step_input.uid, field_names=result.values.filled_field_names()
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


def is_unanswered(*, error: RedisEnterpriseServicesError) -> bool:
    if is_definite_refusal(error=error):
        return False
    if isinstance(error, ClusterRejectedRequestError):
        return is_server_failure(error=error)
    return isinstance(error, (ClusterClientUnansweredError, UnreadableClusterResponseError))
