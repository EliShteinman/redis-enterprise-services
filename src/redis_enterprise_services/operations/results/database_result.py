# The field docstrings below are the field descriptions in the OpenAPI contract.
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.enums.cluster import Environment
from redis_enterprise_services.models.non_empty import NonEmptyList, NonEmptyStr
from redis_enterprise_services.models.stored_database_settings import StoredDatabaseSettings


class DatabasePermissionResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    user_uid: int = Field(examples=[12])
    """The user's uid on this cluster."""

    user_name: str = Field(examples=["app"])
    """The user name, as the cluster stored it."""

    user_password: str | None = Field(examples=["S3cure-Passw0rd"])
    """The user's password, when this operation set it: the one the cluster accepted when the operation
    created the user or changed its password (the cluster never returns passwords). A creation always
    fills it. Null after a permissions update that kept the user's password."""

    acl_uid: int = Field(examples=[9])
    """The uid of the user's ACL on this cluster."""

    acl_rule: str = Field(examples=["+@all ~orders:*"])
    """The user's ACL rule, as the cluster stored it: which commands and which key prefix."""

    role_uid: int = Field(examples=[4])
    """The uid of the user's role on this cluster: the role that links the user to its ACL."""

    role_name: str = Field(examples=["orders-app-role"])
    """The role name, as the cluster stored it."""


class DatabaseEndpointResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    dns_name: NonEmptyStr = Field(examples=["redis-12000.cluster-a.net-a"])
    """The DNS name clients connect to."""

    port: int = Field(examples=[12000])
    """The port clients connect to."""

    addr: NonEmptyList[str] = Field(examples=[["10.0.0.5"]])
    """The endpoint's IP addresses."""


class DatabaseAccessResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    endpoints: NonEmptyList[DatabaseEndpointResult]
    """How clients reach the database on this cluster, as the cluster reports it. At least one, and every
    endpoint has its DNS name, port and addresses."""


class ClusterDatabaseResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    db_uid: int = Field(examples=[7])
    """The database uid on this cluster."""

    default_user_password: str | None = Field(default=None, repr=False, examples=["D3fault-Passw0rd"])
    """The password of the database's default user on this cluster, as the cluster returned it. It opens the
    whole database, so show it to administrators only. Empty when the database is open without a password.
    Null when the cluster did not return one."""

    settings: StoredDatabaseSettings
    """Every field of the creation model (spec.database), as the database stored it on this cluster, read
    back after it became active."""

    permissions: list[DatabasePermissionResult]
    """One entry per user: the user, its ACL and its role, which are created and deleted together. The link
    between each role and its ACL was checked on the database read at the end."""


class DatabaseClusterResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    cluster: str = Field(examples=["cluster-a.net-a"])
    """The FQDN of the cluster, as written in the service configuration."""

    cluster_url: str = Field(examples=["https://cluster-a.net-a:9443"])
    """The API address of the cluster."""

    network: str = Field(examples=["net-a"])
    """The network of the cluster."""

    site: str = Field(examples=["NY"])
    """The site of the cluster."""

    environment: Environment = Field(examples=["PROD"])
    """The environment of the cluster."""

    access: DatabaseAccessResult
    """How clients connect to the database on this cluster."""

    db: ClusterDatabaseResult
    """The database on this cluster, as the cluster stored it."""


class DatabaseResult(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(use_attribute_docstrings=True)

    kind: Literal["single_site"] = Field(examples=["single_site"])
    """The kind of the database: single_site, a database on one cluster. The value is the name of the kind
    in the service configuration."""

    name: str = Field(examples=["orders"])
    """The database name, as the cluster stored it."""

    memory_size: int = Field(examples=[1073741824])
    """The memory limit in bytes, as the cluster stored it."""

    cluster: DatabaseClusterResult
    """The cluster that holds the database."""
