from typing import Annotated, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from redis_enterprise_services.planning.spec.database_spec import (
    USER_NAME_PATTERN,
    reject_user_name_with_separator,
)
from redis_enterprise_services.sequences.repeated_values import reject_repeated


class DesiredUser(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    name: Annotated[str, AfterValidator(reject_user_name_with_separator)] = Field(
        json_schema_extra={"pattern": USER_NAME_PATTERN}, examples=["app"]
    )
    """The user name. A name the database has (in its permissions) keeps that user; a new name adds a user,
    with its own role and ACL limited to this database. Without '-', and not taken on the cluster when it is
    added. It must fit Redis's rule for user names, and the ACL and role names the service builds from it
    must fit Redis's rule for those names; otherwise the request is refused at once with invalid_name."""

    acl_rule: str = Field(examples=["+@all ~orders:*"])
    """The user's Redis ACL rule on this database, in the syntax of the creation's acl_rule. A kept user's
    ACL gets this rule when it holds another one."""

    password: str | None = Field(default=None, min_length=1, examples=["N3w-Passw0rd"])
    """Required for a user that is added. For a kept user: a new password, or not sent to keep the current
    one. From redis_rules.password_min_length (8) to redis_rules.password_max_length (100) characters of
    the service config. A password cannot be undone: the cluster never returns the old one."""


def reject_repeated_desired_users(users: list[DesiredUser]) -> list[DesiredUser]:
    reject_repeated(what="user names", values=[user.name for user in users])
    return users


type UniqueDesiredUsers = Annotated[list[DesiredUser], AfterValidator(reject_repeated_desired_users)]
