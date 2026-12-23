# The field docstrings below are the field descriptions in the OpenAPI contract.
import re
from typing import Annotated, ClassVar, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redis_enterprise_services.consts.redis_rules import (
    CRDB_COMPRESSION_MAX,
    CRDB_COMPRESSION_MIN,
    NAME_SEPARATOR,
)
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.sequences.repeated_values import reject_repeated

USER_NAME_PATTERN: str = f"^[^{re.escape(NAME_SEPARATOR)}]+$"
USER_NAME_REGEX: re.Pattern[str] = re.compile(USER_NAME_PATTERN)


def reject_user_name_with_separator(name: str) -> str:
    if not USER_NAME_REGEX.fullmatch(name):
        raise ValueError(f"a user name is not empty and has no '{NAME_SEPARATOR}'")
    return name


class DatabaseUserSpec(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    name: Annotated[str, AfterValidator(reject_user_name_with_separator)] = Field(
        json_schema_extra={"pattern": USER_NAME_PATTERN}, examples=["app"]
    )
    """The user name in the cluster, used to connect to the database. Without '-', and not taken on the
    cluster. It must fit Redis's rule for user names, and the ACL and role names the service builds from it
    (by its name templates) must fit Redis's rule for those names; otherwise the request is refused at once
    with invalid_name."""

    password: NonEmptyStr = Field(examples=["S3cure-Passw0rd"])
    """The user's password, at least 8 characters (Redis's lowest password_min_length; a cluster set higher
    refuses a shorter one) and at most 100. The result returns it in the user's permission: the cluster never
    returns a password, so it is the one the cluster accepted when it created the user."""

    acl_rule: str = Field(examples=["+@all ~orders:*"])
    """A Redis ACL rule for this user on this database: which commands and which keys. Words separated by
    spaces: +@category, -@category, +command, -command, ~keys, %R~keys, %W~keys, %RW~keys, &channels,
    allkeys, allcommands, nocommands, resetkeys, allchannels, resetchannels, on, off. Password settings (>,
    <, #, nopass, resetpass, reset) are refused: the password comes from the password field. The cluster
    checks that the commands and categories exist. Up to the configured length, and only with letters,
    digits and the configured symbols."""


def reject_repeated_users(users: list[DatabaseUserSpec]) -> list[DatabaseUserSpec]:
    reject_repeated(what="user names", values=[user.name for user in users])
    return users


type UniqueDatabaseUsers = Annotated[list[DatabaseUserSpec], AfterValidator(reject_repeated_users)]


class DatabaseSpec(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    database: NewDatabase
    """The database to create."""

    users: UniqueDatabaseUsers = Field(default_factory=list)
    """Users to create with the database, each with its own role and ACL limited to this database. Each
    name once."""

    def with_database(self, *, database: NewDatabase) -> Self:
        return self.model_copy(update={"database": database})


class CrdbSpec(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    causal_consistency: bool | None = Field(default=None, examples=[False])
    """Whether the Active-Active database keeps causal consistency between its sites. Not sent: the value
    configured for the environment and network."""

    encryption: bool | None = Field(default=None, examples=[True])
    """Whether the traffic between the sites of the Active-Active database is encrypted. Not sent: the
    value configured for the environment and network."""

    compression: int | None = Field(
        default=None, ge=CRDB_COMPRESSION_MIN, le=CRDB_COMPRESSION_MAX, examples=[3]
    )
    """The compression level of the traffic between the sites, from 0 (none) to 6 (highest), one value for
    every site.
    Not sent: the value configured for the environment and network."""


class ActiveActiveSpec(DatabaseSpec):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    crdb: CrdbSpec | None = None
    """The settings of the Active-Active database itself. A field not sent, or the whole object not sent,
    takes the values configured for the environment and network."""
