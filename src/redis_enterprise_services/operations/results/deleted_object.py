from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class DeletedObject(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster the object was on."""

    resource_type: ClusterResourceKind = Field(examples=["database"])
    """What kind of object it was."""

    uid: int = Field(examples=[7])
    """The object's uid on the cluster."""

    name: str = Field(examples=["orders"])
    """The object's name."""

    already_gone: bool = Field(examples=[False])
    """true when the object was no longer on the cluster when the delete reached it: someone or an earlier
    delete had removed it. After a lost answer and a retry, it can also be true for an object this delete
    removed. Either way the object is not on the cluster."""
