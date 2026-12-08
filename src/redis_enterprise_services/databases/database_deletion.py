import logging

from redis_enterprise_services.consts.cluster_api import STATUS_FIELD
from redis_enterprise_services.consts.databases import DATABASE_BUSY_ERROR_CODE, DATABASE_DELETING_STATUS
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.cluster_objects import ClusterObject, DeletionStarted
from redis_enterprise_services.exceptions.cluster import ClusterRejectedRequestError
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository

logger: logging.Logger = logging.getLogger(name=__name__)


def start_or_join_deletion(
    *, repository: RestResourceRepository[DatabaseToCreate], uid: int
) -> DeletionStarted:
    try:
        return repository.start_deletion(uid=uid)
    except ClusterRejectedRequestError as error:
        if not is_busy_deleting(error=error, repository=repository, uid=uid):
            raise
        logger.info(msg=f"database {uid} is already being deleted, waiting for it")
        return DeletionStarted(action_uid=None)


def is_busy_deleting(
    *, error: ClusterRejectedRequestError, repository: RestResourceRepository[DatabaseToCreate], uid: int
) -> bool:
    return error.cluster_error_code == DATABASE_BUSY_ERROR_CODE and is_deleting(
        repository=repository, uid=uid
    )


def is_deleting(*, repository: RestResourceRepository[DatabaseToCreate], uid: int) -> bool:
    database: ClusterObject = repository.read(uid=uid)
    return database.fields.get(STATUS_FIELD) == DATABASE_DELETING_STATUS
