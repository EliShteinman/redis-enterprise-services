from collections.abc import Iterator

from pydantic import BaseModel, ConfigDict, TypeAdapter

from redis_enterprise_services.config.clusters.cluster_access import ClusterAccess, cluster_access
from redis_enterprise_services.config.clusters.tree_entries import (
    ActiveActiveValues,
    ClusterEntry,
    ClusterTree,
    EnvironmentEntry,
    EnvironmentOrNetworkValues,
    LevelValues,
    NetworkEntry,
    SiteEntry,
)
from redis_enterprise_services.config.config_files import config_section
from redis_enterprise_services.consts.cluster_api import CLUSTER_API_SCHEME
from redis_enterprise_services.enums.cluster import Environment
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.sequences.repeated_values import reject_repeated
from redis_enterprise_services.urls.url_format import comparable_url

PORT_SEPARATOR: str = ":"


CLUSTERS_SECTION: str = "clusters"


def cluster_tree_from_files() -> ClusterTree:
    return TypeAdapter(ClusterTree).validate_python(config_section(section=CLUSTERS_SECTION))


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
    merged: CrdbValues = CrdbValues()
    for level in levels:
        merged = merged.overridden_by(other=level.crdb)
    return merged


def api_url_of(*, fqdn: str, api_port: int) -> str:
    if PORT_SEPARATOR in fqdn:
        return f"{CLUSTER_API_SCHEME}://{fqdn}"
    return f"{CLUSTER_API_SCHEME}://{fqdn}{PORT_SEPARATOR}{api_port}"
