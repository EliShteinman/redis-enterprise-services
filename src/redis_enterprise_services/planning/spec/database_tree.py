from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from redis_enterprise_services.sequences.repeated_values import reject_repeated


class UserTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    user_uid: int
    """The user's uid, from the permission in the last result."""

    user_name: str
    """The user name, from the permission in the last result."""

    role_uid: int
    """The uid of the user's role, from the last result."""

    role_name: str
    """The name of the user's role, from the last result."""

    acl_uid: int
    """The uid of the user's ACL, from the last result."""


def reject_repeated_user_names(permissions: list[UserTree]) -> list[UserTree]:
    reject_repeated(what="user names", values=[user.user_name for user in permissions])
    return permissions


class DatabaseTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    db_uid: int
    """The database uid on this cluster, from the last result."""

    name: str
    """The database name, from the last result."""

    permissions: list[UserTree] = Field(default_factory=list)
    """Every permission of the last result: one per user. Each user name once."""

    @field_validator("permissions")
    @classmethod
    def reject_a_user_named_twice(cls, permissions: list[UserTree]) -> list[UserTree]:
        return reject_repeated_user_names(permissions)


class SiteTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    cluster: str = Field(examples=["cluster-a.net-a"])
    """The FQDN of the site's cluster: the cluster field of this site in the last result."""

    instance_id: int
    """This site's instance id in the CRDB, from the last result."""

    db_uid: int
    """The local database uid on this site, from the last result."""

    permissions: list[UserTree] = Field(default_factory=list)
    """Every permission of this site in the last result: one per user. Each user name once."""

    @field_validator("permissions")
    @classmethod
    def reject_a_user_named_twice(cls, permissions: list[UserTree]) -> list[UserTree]:
        return reject_repeated_user_names(permissions)

    def database_tree(self, *, name: str) -> DatabaseTree:
        return DatabaseTree(db_uid=self.db_uid, name=name, permissions=self.permissions)


class CrdbTree(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    crdb_guid: UUID
    """The CRDB guid, from the last result."""

    name: str
    """The database name, from the last result."""

    sites: list[SiteTree] = Field(min_length=1)
    """Every current site of the CRDB. The first one sends the CRDB command."""
