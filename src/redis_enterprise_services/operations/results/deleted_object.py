from uuid import UUID

from pydantic import BaseModel, Field

from redis_enterprise_services.enums.operation import ResourceType


class DeletedObject(BaseModel):
    cluster_url: str = Field(
        description="The cluster the object was on.", examples=["https://cluster-a.net-a:9443"]
    )
    resource_type: ResourceType = Field(description="What kind of object it was.", examples=["database"])
    uid: int | None = Field(
        description="The object's uid on the cluster. Null for a crdb, which crdb_guid names instead.",
        examples=[7],
    )
    crdb_guid: UUID | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Only for a crdb: its guid. The crdb item is reported on the site that sent the CRDB "
        "delete, and a database item follows for the local database of every site, which the CRDB delete "
        "removes.",
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )
    name: str = Field(description="The object's name.", examples=["orders"])
    already_gone: bool = Field(
        description="true when the object was no longer on the cluster when the delete reached it: someone "
        "or an earlier delete had removed it. After a lost answer and a retry, it can also be true for an "
        "object this delete removed. Either way the object is not on the cluster.",
        examples=[False],
    )
