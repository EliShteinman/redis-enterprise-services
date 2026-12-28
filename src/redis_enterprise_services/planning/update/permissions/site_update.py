from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.keys import update_acl_step_key
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.update.permissions.users_diff import UsersDiff, users_diff


class SiteUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: DatabaseTree
    users: list[DesiredUser]
    diff: UsersDiff


def site_update(*, site: Site, tree: DatabaseTree, users: list[DesiredUser]) -> SiteUpdate:
    return SiteUpdate(
        site=site, tree=tree, users=users, diff=users_diff(held=tree.permissions, desired=users)
    )


def update_acl_key(*, update: SiteUpdate, user_name: str) -> str:
    return update.site.keys.of(step_key=update_acl_step_key(user_name=user_name))
