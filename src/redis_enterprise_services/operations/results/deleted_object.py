from operator import is_none
from typing import ClassVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import ClusterResourceKind


class DeletedObject(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The cluster the object was on."""

    resource_type: ClusterResourceKind = Field(examples=["database"])
    """What kind of object it was."""

    uid: int | None = Field(examples=[7])
    """The object's uid on the cluster. Null for a crdb, which crdb_guid names instead."""

    crdb_guid: UUID | None = Field(
        default=None,
        exclude_if=is_none,
        examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"],
    )
    """Only for a crdb: its guid. The crdb item is reported on the site that sent the CRDB delete, and a
    database item follows for the local database of every site, which the CRDB delete removes."""

    name: str = Field(examples=["orders"])
    """The object's name."""

    already_gone: bool = Field(examples=[False])
    """true when the object was no longer on the cluster when its step reached it: someone removed it by hand
    between the tree check and the step, or a retry of the step (after a lost answer) found it already removed
    by this delete. A delete that names an object already gone before it starts is refused (resource_missing).
    Either way the object is not on the cluster."""
