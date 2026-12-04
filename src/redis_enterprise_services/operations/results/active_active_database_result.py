# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from redis_enterprise_services.models.non_empty import NonEmptyList
from redis_enterprise_services.operations.results.database_result import DatabaseClusterResult, DatabaseResult


class CrdbResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    guid: UUID = Field(examples=["d71cefce-4e31-41fd-b654-37cbb2f39a01"])
    """The Active-Active database id."""

    causal_consistency: bool = Field(examples=[False])
    """Whether updates reach every site in the order they depend on each other, as sent and checked."""

    encryption: bool = Field(examples=[False])
    """Whether the sync between the sites is encrypted, as sent and checked."""

    featureset_version: int | None = Field(examples=[12])
    """The CRDB feature set version, set by Redis; null when the cluster did not report it."""

    protocol_version: int | None = Field(examples=[1])
    """The CRDB sync protocol version, set by Redis; null when the cluster did not report it."""

    default_db_config: dict[str, JsonValue] = Field(
        examples=[
            {"name": "orders", "memory_size": 1073741824, "eviction_policy": "noeviction", "port": 12000}
        ]
    )
    """The database settings every site shares, as the CRDB stored them: the settings the service sent,
    without the secrets, plus the few the cluster fills in itself (port, module_list, tls_mode, and
    isSystem on every tag)."""


class ActiveActiveClusterResult(DatabaseClusterResult):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    instance_id: int = Field(examples=[1])
    """The id of this cluster's instance inside the CRDB."""

    compression: int = Field(examples=[3])
    """The compression level of the sync from this cluster's instance (0-6), as sent and checked."""


class ActiveActiveDatabaseResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    kind: Literal["active_active"] = Field(examples=["active_active"])
    """The kind of the database: active_active, a database on several clusters that sync with each other.
    The value is the name of the kind in the service configuration."""

    name: str = Field(examples=["orders"])
    """The database name, as the cluster stored it."""

    memory_size: int = Field(examples=[1073741824])
    """The memory limit in bytes, as the cluster stored it."""

    crdb: CrdbResult
    """The settings of the CRDB itself, as it stored them."""

    clusters: NonEmptyList[ActiveActiveClusterResult]
    """One entry per cluster that holds the database, in the order of the request."""


type AnyDatabaseResult = DatabaseResult | ActiveActiveDatabaseResult
