import logging

from redis_enterprise_services.consts.databases import DATABASE_BUSY_ERROR_CODE, DATABASE_DELETING_STATUS
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted, CreatedResource
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

logger: logging.Logger = logging.getLogger(name=__name__)


def start_or_join_deletion(
    *, repository: RestResourceRepository[DatabaseToCreate, StoredDatabase], uid: int
) -> ActionStarted:
    try:
        return repository.start_deletion(uid=uid)
    except ClusterRejectedRequestError as error:
        if not is_busy_deleting(error=error, repository=repository, uid=uid):
            raise
        logger.info(msg=f"database {uid} is already being deleted, waiting for it")
        return ActionStarted(action_uid=None)


def is_busy_deleting(
    *,
    error: ClusterRejectedRequestError,
    repository: RestResourceRepository[DatabaseToCreate, StoredDatabase],
    uid: int,
) -> bool:
    return error.cluster_error_code == DATABASE_BUSY_ERROR_CODE and is_deleting(
        repository=repository, uid=uid
    )


def is_deleting(*, repository: RestResourceRepository[DatabaseToCreate, StoredDatabase], uid: int) -> bool:
    database: CreatedResource[StoredDatabase] = repository.read(uid=uid)
    return database.fields.status == DATABASE_DELETING_STATUS
