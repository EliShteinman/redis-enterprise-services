# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class DetachedUser(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    user_uid: int = Field(examples=[8])
    """The uid of the user that stayed on the cluster."""

    user_name: str = Field(examples=["app"])
    """The user name."""

    role_uid: int = Field(examples=[6])
    """The uid of the user's role."""

    role_name: str = Field(examples=["orders-app-role"])
    """The name of the user's role."""

    acl_uid: int = Field(examples=[7])
    """The uid of the user's ACL."""


class DetachedSite(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster: str = Field(examples=["cluster-b.net-a"])
    """The FQDN of the cluster that was removed without answering."""

    instance_id: int = Field(examples=[2])
    """The instance id the site had in the CRDB."""

    db_uid: int = Field(examples=[5])
    """The local database that stayed on the cluster. When the cluster is back, clients connected to it can
    still write there, and those writes reach no other site."""

    permissions: list[DetachedUser]
    """Every user, role and ACL that stayed on the cluster."""
