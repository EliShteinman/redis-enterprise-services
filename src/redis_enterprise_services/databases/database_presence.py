import logging

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.rejection_kind import is_gone
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener

logger: logging.Logger = logging.getLogger(name=__name__)


def database_gone_or_unknown(
    *, databases: ResourceRepositoryOpener[DatabaseToCreate], cluster: ClusterAddress, uid: int
) -> bool | None:
    try:
        return is_gone(call=lambda: databases.open(address=cluster).read(uid=uid))
    except RedisEnterpriseServicesError as error:
        logger.warning(msg=f"local database {uid} on {cluster.api_url} cannot be read: {error}")
        return None
