from pydantic import BaseModel, Field

from redis_enterprise_services.enums.operation import ResourceType


class DeletedObject(BaseModel):
    cluster_url: str = Field(
        description="The cluster the object was on.", examples=["https://cluster-a.net-a:9443"]
    )
    resource_type: ResourceType = Field(description="What kind of object it was.", examples=["database"])
    uid: int = Field(description="The object's uid on the cluster.", examples=[7])
    name: str = Field(description="The object's name.", examples=["orders"])
    already_gone: bool = Field(
        description="true when the object was no longer on the cluster when the delete reached it: someone "
        "or an earlier delete had removed it. After a lost answer and a retry, it can also be true for an "
        "object this delete removed. Either way the object is not on the cluster.",
        examples=[False],
    )
