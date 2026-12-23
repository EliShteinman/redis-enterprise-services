# The field docstrings below are the field descriptions in the OpenAPI contract.
from operator import is_none
from typing import ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    AnyDatabaseResult,
)
from redis_enterprise_services.operations.results.deleted_object import DeletedObject
from redis_enterprise_services.operations.results.detached_site import DetachedSite

CLEANLY_ENDED_STATUSES: frozenset[OperationStatus] = frozenset(
    {OperationStatus.SUCCEEDED, OperationStatus.REJECTED, OperationStatus.ROLLED_BACK}
)


class Operation(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        json_schema_serialization_defaults_required=True, use_attribute_docstrings=True
    )

    trace_id: str = Field(examples=["4bf92f3577b34da6a3ce929d0e0e4736"])
    """The trace ID of the request that started the operation."""

    status: OperationStatus = Field(default=OperationStatus.RUNNING, examples=["succeeded"])
    """running: still running. succeeded: done. rejected: refused before anything changed. rolled_back:
    failed, and everything was undone. requires_manual_intervention: failed, and not everything was undone
    (see not_rolled_back, which is missing when the service stopped mid-run: then an operator checks what
    was left), or the pod stopped after the run succeeded and before it saved the operation (a creation:
    the database exists, but database is null; a delete: the objects are gone, but deleted is missing; a
    permissions update: the permissions are changed, but database is null)."""

    database: AnyDatabaseResult | None = Field(default=None, discriminator="kind")
    """The database as the cluster reported it when the operation ended, when it succeeded. Also after a
    permissions update that stopped at or after its first password or user removal with nothing undone
    (requires_manual_intervention): the database as read just before those steps, with user_password only
    for the passwords that were set; and after a site removal that stopped once the site had left: the
    remaining sites as read just before the removal. Store it and send it as the tree of the next command.
    Otherwise null, also when the update undid its changes and an undo failed."""

    deleted: list[DeletedObject] | None = Field(default=None, exclude_if=is_none)
    """Only for a delete, a site removal or a site purge that succeeded: every object it removed, or found
    already gone."""

    detached_site: DetachedSite | None = Field(default=None, exclude_if=is_none)
    """Only for a forced site removal that succeeded: what stayed on the cluster that did not answer, as the
    request described it. Store it, and send it as site to POST /v1/crdbs/sites/purge when the cluster is
    back."""

    error: PublicError | None = Field(default=None, exclude_if=is_none)
    """Why the operation did not succeed. Present for every status except running and succeeded."""

    not_rolled_back: list[RemainingResource] | None = Field(default=None, exclude_if=is_none)
    """What stayed on the clusters when the operation did not succeed: for a creation what it created and
    did not undo, for a delete what it did not delete. For a permissions update that undid its changes
    (it stopped before its first password or user removal, or at the first one, and an undo failed): what
    it created or changed and did not undo; when it stopped before that step on an outcome it could not
    find, with nothing undone because the first request may still reach the cluster: what it created or
    changed, and the object of that step (such as an ACL whose rule may have changed) with the step's error;
    when it stopped at or after that step with nothing undone: each user whose password it did not set, and
    each user, role and ACL it did not remove. Empty when everything was undone or nothing changed."""

    def has_ended_cleanly(self) -> bool:
        return self.status in CLEANLY_ENDED_STATUSES

    @classmethod
    def rejected(cls, *, trace_id: str, error: PublicError) -> Self:
        return cls(trace_id=trace_id, status=OperationStatus.REJECTED, error=error)

    @classmethod
    def failed(
        cls,
        *,
        trace_id: str,
        status: OperationStatus,
        error: PublicError,
        not_rolled_back: list[RemainingResource] | None = None,
        database: AnyDatabaseResult | None = None,
    ) -> Self:
        return cls(
            trace_id=trace_id,
            status=status,
            error=error_fitting_status(error=error, status=status),
            not_rolled_back=not_rolled_back,
            database=database,
        )


def error_fitting_status(*, error: PublicError, status: OperationStatus) -> PublicError:
    if status is OperationStatus.REQUIRES_MANUAL_INTERVENTION:
        return error.needing_investigation()
    return error
