from pydantic import BaseModel

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields

type InstanceValues = dict[int, DatabaseFields]


class CrdbInstancesSnapshot(BaseModel):
    values_by_instance: InstanceValues
