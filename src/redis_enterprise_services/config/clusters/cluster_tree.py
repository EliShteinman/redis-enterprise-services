from collections.abc import Iterator
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    JsonValue,
    SecretStr,
    TypeAdapter,
    ValidationError,
)

from redis_enterprise_services.config.config_files import config_section
from redis_enterprise_services.config.field_types import Port
from redis_enterprise_services.consts.cluster_api import CLUSTER_API_SCHEME
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.models.non_empty import NonEmptyMap, NonEmptySecret, NonEmptyStr
from redis_enterprise_services.sequences.repeated_values import reject_repeated
from redis_enterprise_services.urls.url_format import comparable_url

PORT_SEPARATOR: str = ":"
CLUSTERS_SECTION: str = "clusters"

type ClusterFqdn = Annotated[
    str, Field(pattern=r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[1-9][0-9]{0,4})?$")
]


class LevelValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: NonEmptyStr | None = None
    password: NonEmptySecret | None = None
    default_user_password: NonEmptySecret | None = None
    api_port: Port | None = None
    database: DatabaseValues = DatabaseValues()


class ActiveActiveValues(BaseModel):
    model_config = ConfigDict(extra="forbid")

    database: DatabaseValues = DatabaseValues()
    crdb: CrdbValues = CrdbValues()


class EnvironmentOrNetworkValues(LevelValues):
    active_active: ActiveActiveValues = ActiveActiveValues()


class ClusterEntry(LevelValues):
    type: ClusterType = ClusterType.GENERIC


class SiteEntry(LevelValues):
    clusters: NonEmptyMap[ClusterFqdn, ClusterEntry]


class NetworkEntry(EnvironmentOrNetworkValues):
    sites: NonEmptyMap[str, SiteEntry]


class EnvironmentEntry(EnvironmentOrNetworkValues):
    networks: NonEmptyMap[str, NetworkEntry]


def upper_keys(tree: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {key.upper(): value for key, value in tree.items()}


type ClusterTree = Annotated[NonEmptyMap[Environment, EnvironmentEntry], BeforeValidator(upper_keys)]


def cluster_tree_from_files() -> ClusterTree:
    return TypeAdapter(ClusterTree).validate_python(config_section(section=CLUSTERS_SECTION))


class ClusterAccess(BaseModel):
    username: str
    password: SecretStr
    default_user_password: SecretStr
    api_port: Port = 9443


class TreePath(BaseModel):
    model_config = ConfigDict(frozen=True)

    environment: Environment
    network: str = ""
    site: str = ""
    levels: list[LevelValues]
    active_active_levels: list[ActiveActiveValues] = []

    def down_to_site(self, *, level: LevelValues, site: str) -> TreePath:
        return self.model_copy(update={"site": site, "levels": [*self.levels, level]})

    def down_to_cluster(self, *, level: LevelValues) -> TreePath:
        return self.model_copy(update={"levels": [*self.levels, level]})

    def down_to_network(self, *, level: EnvironmentOrNetworkValues, network: str) -> TreePath:
        return self.model_copy(
            update={
                "network": network,
                "levels": [*self.levels, level],
                "active_active_levels": [*self.active_active_levels, level.active_active],
            }
        )


def configured_clusters(*, tree: ClusterTree) -> list[ConfiguredCluster]:
    clusters: list[ConfiguredCluster] = list(walk(tree=tree))
    reject_repeated(what="cluster FQDNs", values=[cluster.fqdn.lower() for cluster in clusters])
    reject_repeated(
        what="cluster API URLs", values=[comparable_url(url=cluster.api_url) for cluster in clusters]
    )
    return clusters


def walk(*, tree: ClusterTree) -> Iterator[ConfiguredCluster]:
    for environment, entry in tree.items():
        yield from clusters_of_environment(
            entry=entry,
            path=TreePath(
                environment=environment, levels=[entry], active_active_levels=[entry.active_active]
            ),
        )


def clusters_of_environment(*, entry: EnvironmentEntry, path: TreePath) -> Iterator[ConfiguredCluster]:
    for name, network in entry.networks.items():
        yield from clusters_of_network(entry=network, path=path.down_to_network(level=network, network=name))


def clusters_of_network(*, entry: NetworkEntry, path: TreePath) -> Iterator[ConfiguredCluster]:
    for name, site in entry.sites.items():
        yield from clusters_of_site(entry=site, path=path.down_to_site(level=site, site=name))


def clusters_of_site(*, entry: SiteEntry, path: TreePath) -> Iterator[ConfiguredCluster]:
    for fqdn, cluster in entry.clusters.items():
        yield configured_cluster(fqdn=fqdn, entry=cluster, path=path.down_to_cluster(level=cluster))


def configured_cluster(*, fqdn: str, entry: ClusterEntry, path: TreePath) -> ConfiguredCluster:
    access: ClusterAccess = cluster_access(fqdn=fqdn, levels=path.levels)
    return ConfiguredCluster(
        fqdn=fqdn,
        environment=path.environment,
        network=path.network,
        site=path.site,
        type=entry.type,
        api_url=api_url_of(fqdn=fqdn, api_port=access.api_port),
        credentials=ClusterCredentials(username=access.username, password=access.password),
        default_user_password=access.default_user_password,
        database_override_levels=[level.database for level in path.levels],
        active_active_database_override_levels=[level.database for level in path.active_active_levels],
        crdb_overrides=merged_crdb_values(levels=path.active_active_levels),
    )


def merged_crdb_values(*, levels: list[ActiveActiveValues]) -> CrdbValues:
    return CrdbValues(
        **{
            name: value
            for level in levels
            for name, value in level.crdb.model_dump(exclude_none=True).items()
        }
    )


def cluster_access(*, fqdn: str, levels: list[LevelValues]) -> ClusterAccess:
    merged: dict[str, object] = {}
    for level in levels:
        merged.update(level.model_dump(include=set(ClusterAccess.model_fields), exclude_none=True))
    try:
        return ClusterAccess.model_validate(merged)
    except ValidationError as error:
        missing: list[str] = [str(detail["loc"][0]) for detail in error.errors()]
        raise ValueError(
            f"cluster {fqdn} has no {', '.join(missing)}: set it on the cluster or on a level above it"
        ) from None


def api_url_of(*, fqdn: str, api_port: int) -> str:
    if PORT_SEPARATOR in fqdn:
        return f"{CLUSTER_API_SCHEME}://{fqdn}"
    return f"{CLUSTER_API_SCHEME}://{fqdn}{PORT_SEPARATOR}{api_port}"
