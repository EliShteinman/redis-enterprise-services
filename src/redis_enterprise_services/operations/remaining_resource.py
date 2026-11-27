from pydantic import BaseModel, Field

from redis_enterprise_services.enums.operation import ResourceType


class RemainingResource(BaseModel):
    cluster_url: str = Field(
        description="The cluster the resource is on.", examples=["https://cluster-a.net-a:9443"]
    )
    resource_type: ResourceType = Field(
        description="permissions are the role-to-ACL links of the database.",
        examples=["acl"],
    )
    name: str = Field(
        description="The resource name. For permissions: the database name.", examples=["orders-app-acl"]
    )
    uid: int | None = Field(
        description="The resource uid on the cluster, or null when it is unknown whether it was created. "
        "For permissions: the database uid.",
        examples=[11],
    )
    last_error: str | None = Field(
        description="The last error of the resource, as '<code>: <message>': of its undo when the undo "
        "failed, otherwise of its step. The code is one of the error.code values. Null when there was none.",
        examples=["cluster_unavailable: relay is down"],
    )
