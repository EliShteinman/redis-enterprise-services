from typing import ClassVar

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
