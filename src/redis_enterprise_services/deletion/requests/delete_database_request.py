from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_tree import DatabaseTree


class DeleteDatabaseTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    cluster: str = Field(
        description="The FQDN of the cluster that holds the database: the cluster field of the creation "
        "result.",
        examples=["cluster-a.net-a"],
    )


class DeleteDatabaseRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    target: DeleteDatabaseTarget = Field(description="Where the database is.")
    database: DatabaseTree = Field(
        description="What the creation made: the database and every user permission, as the creation "
        "result reported them. The delete removes exactly these objects, and refuses when the cluster holds "
        "anything else on them."
    )
