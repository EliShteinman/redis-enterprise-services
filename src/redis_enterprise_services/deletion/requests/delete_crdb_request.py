from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class DeleteCrdbRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    crdb: CrdbTree = Field(
        description="What the creation made: the CRDB and, per site, its local database and every user "
        "permission, as the creation result reported them. The delete removes exactly these objects, and "
        "refuses when a cluster holds anything else on them or when any site does not answer."
    )
