from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields


class DatabaseFieldsSnapshot(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(hide_input_in_errors=True)

    values: DatabaseFields
    cluster_state_id: int
