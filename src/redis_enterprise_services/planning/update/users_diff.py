import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import UserTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser

logger: logging.Logger = logging.getLogger(name=__name__)


class KeptUser(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    held: UserTree
    desired: DesiredUser


class NewPassword(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    held: UserTree
    password: str = Field(repr=False)


class UsersDiff(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    added: list[DesiredUser]
    kept: list[KeptUser]
    removed: list[UserTree]

    def changes_the_role_permissions(self) -> bool:
        return bool(self.added or self.removed)

    def kept_user_names(self) -> set[str]:
        return {user.held.user_name for user in self.kept}

    def new_passwords(self) -> list[NewPassword]:
        return [
            NewPassword(held=user.held, password=user.desired.password)
            for user in self.kept
            if user.desired.password is not None
        ]

    def kept_named(self, *, name: str) -> KeptUser | None:
        return next((user for user in self.kept if user.held.user_name == name), None)


def users_diff(*, held: list[UserTree], desired: list[DesiredUser]) -> UsersDiff:
    held_by_name: dict[str, UserTree] = {user.user_name: user for user in held}
    desired_names: set[str] = {user.name for user in desired}
    return UsersDiff(
        added=[user for user in desired if user.name not in held_by_name],
        kept=[
            KeptUser(held=held_by_name[user.name], desired=user)
            for user in desired
            if user.name in held_by_name
        ],
        removed=[user for user in held if user.user_name not in desired_names],
    )


def reject_added_users_without_a_password(*, diff: UsersDiff) -> None:
    missing: list[str] = [user.name for user in diff.added if user.password is None]
    if missing:
        message: str = f"users {missing} are added and have no password"
        logger.warning(msg=message)
        raise InvalidRequestValueError(message=message)


def as_new_user(*, user: DesiredUser) -> DatabaseUserSpec:
    if user.password is None:
        raise InvalidRequestValueError(message=f"user {user.name} is added and has no password")
    return DatabaseUserSpec(name=user.name, password=user.password, acl_rule=user.acl_rule)
