from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    user_uid: int = Field(description="The user's uid, from the permission in the creation result.")
    user_name: str = Field(description="The user name, from the permission in the creation result.")
    role_uid: int = Field(description="The uid of the user's role, from the creation result.")
    role_name: str = Field(description="The name of the user's role, from the creation result.")
    acl_uid: int = Field(description="The uid of the user's ACL, from the creation result.")


class DatabaseTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    db_uid: int = Field(description="The database uid on this cluster, from the creation result.")
    name: str = Field(description="The database name, from the creation result.")
    permissions: list[UserTree] = Field(
        default_factory=list, description="Every permission of the creation result: one per user."
    )


class SiteTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    cluster: str = Field(
        description="The FQDN of the site's cluster: the cluster field of this site in the creation result.",
        examples=["cluster-a.net-a"],
    )
    instance_id: int = Field(description="This site's instance id in the CRDB, from the creation result.")
    db_uid: int = Field(description="The local database uid on this site, from the creation result.")
    permissions: list[UserTree] = Field(
        default_factory=list,
        description="Every permission of this site in the creation result: one per user.",
    )

    def database_tree(self, *, name: str) -> DatabaseTree:
        return DatabaseTree(db_uid=self.db_uid, name=name, permissions=self.permissions)


class CrdbTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    crdb_guid: UUID = Field(description="The CRDB guid, from the creation result.")
    name: str = Field(description="The database name, from the creation result.")
    sites: list[SiteTree] = Field(
        min_length=1,
        description="Every current site of the CRDB. The first one sends the CRDB delete.",
    )
