from operator import is_none

from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb, CrdbInstance
from redis_enterprise_services.exceptions.cluster import IncompleteClusterObjectError


def compression_on(*, crdb: Crdb, api_url: str) -> int:
    instance: CrdbInstance | None = crdb.instance_on(api_url=api_url)
    if not instance or is_none(instance.compression):
        raise IncompleteClusterObjectError(
            message=f"CRDB {crdb.guid} lists no compression for its instance on "
            f"{api_url}, so the new site cannot match it"
        )
    return instance.compression
