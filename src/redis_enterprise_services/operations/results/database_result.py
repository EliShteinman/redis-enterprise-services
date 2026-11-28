from typing import Literal

from pydantic import BaseModel, Field, JsonValue

from redis_enterprise_services.enums.cluster import Environment


class DatabasePermissionResult(BaseModel):
    user_uid: int = Field(description="The user's uid on this cluster.", examples=[12])
    user_name: str = Field(description="The user name, as the cluster stored it.", examples=["app"])
    user_password: str = Field(
        description="The user's password: the one the cluster accepted when it created the user "
        "(the cluster never returns passwords).",
        examples=["S3cure-Passw0rd"],
    )
    acl_uid: int = Field(description="The uid of the user's ACL on this cluster.", examples=[9])
    acl_rule: str = Field(
        description="The user's ACL rule, as the cluster stored it: which commands and which key prefix.",
        examples=["+@all ~orders:*"],
    )
    role_uid: int = Field(
        description="The uid of the user's role on this cluster: the role that links the user to its ACL.",
        examples=[4],
    )
    role_name: str = Field(
        description="The role name, as the cluster stored it.", examples=["orders-app-role"]
    )


class DatabaseEndpointResult(BaseModel):
    dns_name: str = Field(
        min_length=1, description="The DNS name clients connect to.", examples=["redis-12000.cluster-a.net-a"]
    )
    port: int = Field(description="The port clients connect to.", examples=[12000])
    addr: list[str] = Field(min_length=1, description="The endpoint's IP addresses.", examples=[["10.0.0.5"]])


class DatabaseAccessResult(BaseModel):
    endpoints: list[DatabaseEndpointResult] = Field(
        min_length=1,
        description="How clients reach the database on this cluster, as the cluster reports it. At least "
        "one, and every endpoint has its DNS name, port and addresses.",
    )


class ClusterDatabaseResult(BaseModel):
    db_uid: int = Field(description="The database uid on this cluster.", examples=[7])
    settings: dict[str, JsonValue] = Field(
        description="Every field of the creation model (spec.database), as the database stored it on this "
        "cluster, read back after it became active.",
        examples=[
            {"name": "orders", "memory_size": 1073741824, "replication": True, "data_persistence": "aof"}
        ],
    )
    permissions: list[DatabasePermissionResult] = Field(
        description="One entry per user: the user, its ACL and its role, which are created and deleted "
        "together. The link between each role and its ACL was checked on the database read at the end."
    )


class DatabaseClusterResult(BaseModel):
    cluster: str = Field(
        description="The FQDN of the cluster, as written in the service configuration.",
        examples=["cluster-a.net-a"],
    )
    cluster_url: str = Field(
        description="The API address of the cluster.",
        examples=["https://cluster-a.net-a:9443"],
    )
    network: str = Field(description="The network of the cluster.", examples=["net-a"])
    site: str = Field(description="The site of the cluster.", examples=["NY"])
    environment: Environment = Field(description="The environment of the cluster.", examples=["PROD"])
    access: DatabaseAccessResult = Field(description="How clients connect to the database on this cluster.")
    db: ClusterDatabaseResult = Field(description="The database on this cluster, as the cluster stored it.")


class DatabaseResult(BaseModel):
    kind: Literal["single_site"] = Field(
        description="The kind of the database: single_site, a database on one cluster. The value is the "
        "name of the kind in the service configuration.",
        examples=["single_site"],
    )
    name: str = Field(description="The database name, as the cluster stored it.", examples=["orders"])
    memory_size: int = Field(
        description="The memory limit in bytes, as the cluster stored it.", examples=[1073741824]
    )
    cluster: DatabaseClusterResult = Field(description="The cluster that holds the database.")
