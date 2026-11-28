from uuid import UUID

from pydantic import BaseModel, Field

from redis_enterprise_services.enums.operation import ResourceType


class RemainingResource(BaseModel):
    cluster_url: str = Field(
        description="The cluster the resource is on.", examples=["https://cluster-a.net-a:9443"]
    )
    resource_type: ResourceType = Field(
        description="crdb is the Active-Active database itself; after a creation it stands for its local "
        "databases on every site too, after a delete each local database is its own database item. "
        "permissions are the role-to-ACL links of the database.",
        examples=["crdb"],
    )
    name: str = Field(
        description="The resource name. For permissions and crdb: the database name.",
        examples=["orders"],
    )
    uid: int | None = Field(
        description="The resource uid on the cluster, or null when it is unknown whether it was created. "
        "For permissions: the database uid. Always null for crdb and for Active-Active permissions, which "
        "crdb_guid identifies instead.",
        examples=[None],
    )
    crdb_guid: UUID | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Only for crdb and Active-Active permissions: the CRDB guid. For crdb, missing when it "
        "is unknown whether the CRDB was created. A crdb item and an Active-Active permissions item, which "
        "covers every site, are reported on the coordinator, the first site.",
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )
    last_error: str | None = Field(
        description="The last error of the resource, as '<code>: <message>': of its undo when the undo "
        "failed, otherwise of its step. The code is one of the error.code values. Null when there was none.",
        examples=["cluster_unavailable: relay is down"],
    )
