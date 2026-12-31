from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import UniqueDesiredUsers


class UpdateCrdbPermissionsRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result reported
    them. The update refuses when a cluster no longer holds exactly these objects or when any site does not
    answer."""

    users: UniqueDesiredUsers
    """Every user the database should have on every site when the update ends, each name once. Per site, a
    user of its permissions that is not here is removed with its role and ACL, and a name that is not in its
    permissions is added: such a user needs a password, the same on every site. Empty removes every user."""
