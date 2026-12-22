import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_gone
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.dtos.cluster.stored_objects import StoredDatabase
from redis_enterprise_services.enums.database import DatabasePresence
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener

logger: logging.Logger = logging.getLogger(name=__name__)


def read_database_presence(
    *,
    databases: ResourceRepositoryOpener[DatabaseToCreate, StoredDatabase],
    cluster: ClusterAddress,
    uid: int,
) -> DatabasePresence:
    try:
        gone: bool = is_gone(call=lambda: databases.open(address=cluster).read(uid=uid))
    except RedisEnterpriseServicesError as error:
        logger.warning(msg=f"local database {uid} on {cluster.api_url} cannot be read: {error}")
        return DatabasePresence.UNREADABLE
    return DatabasePresence.GONE if gone else DatabasePresence.EXISTS
