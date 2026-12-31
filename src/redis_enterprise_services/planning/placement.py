# The field docstrings below are the field descriptions in the OpenAPI contract.
import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.planning import (
    DuplicateSitesError,
    InvalidRequestValueError,
    MixedNetworksError,
    NoMatchingClusterError,
)
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.models.non_empty import NonEmptyStr
from redis_enterprise_services.sequences.repeated_values import repeated_values

logger: logging.Logger = logging.getLogger(name=__name__)


class SitePlacement(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, use_attribute_docstrings=True
    )

    environment: Environment = Field(examples=["PROD"])
    """The environment of the cluster."""

    network: str = Field(examples=["net-a"])
    """The network the cluster is in, as named in the service configuration."""

    site: str = Field(examples=["NY"])
    """The site of the cluster, as named in the service configuration."""

    cluster: NonEmptyStr = Field(examples=["generic"])
    """generic: the service picks a generic cluster at the site. Any other value: the FQDN of a dedicated
    cluster, as written in the service configuration."""

    def describe(self) -> str:
        return f"{self.environment}/{self.network}/{self.site}/{self.cluster}"


def resolve_cluster(*, clusters: list[ConfiguredCluster], placement: SitePlacement) -> ConfiguredCluster:
    candidates: list[ConfiguredCluster] = [
        cluster for cluster in clusters if fits_placement(cluster=cluster, placement=placement)
    ]
    match candidates:
        case []:
            message: str = f"no cluster is configured for {placement.describe()}"
            logger.warning(msg=message)
            raise NoMatchingClusterError(message=message)
        case [only_cluster]:
            logger.info(msg=f"{placement.describe()} resolves to cluster {only_cluster.fqdn}")
            return only_cluster
        case _:
            fqdns: list[str] = [candidate.fqdn for candidate in candidates]
            message = f"{placement.describe()} has several generic clusters {fqdns}, and no way to choose"
            logger.error(msg=message)
            raise ConfigurationError(message=message)


def fits_placement(*, cluster: ConfiguredCluster, placement: SitePlacement) -> bool:
    at_site: bool = (
        cluster.environment == placement.environment
        and cluster.network == placement.network
        and cluster.site == placement.site
    )
    if placement.cluster == ClusterType.GENERIC:
        return at_site and cluster.type is ClusterType.GENERIC
    return at_site and cluster.type is not ClusterType.GENERIC and cluster.fqdn == placement.cluster


def address_of(*, cluster: ConfiguredCluster) -> ClusterAddress:
    return ClusterAddress(network=cluster.network, api_url=cluster.api_url)


def distinct_clusters_named(
    *, clusters: list[ConfiguredCluster], fqdns: list[str]
) -> list[ConfiguredCluster]:
    named: list[ConfiguredCluster] = [cluster_named(clusters=clusters, fqdn=fqdn) for fqdn in fqdns]
    reject_a_cluster_named_by_two_sites(clusters=named)
    return named


def cluster_named(*, clusters: list[ConfiguredCluster], fqdn: str) -> ConfiguredCluster:
    for cluster in clusters:
        if cluster.fqdn.lower() == fqdn.lower():
            return cluster
    message: str = f"no cluster with FQDN {fqdn} is configured"
    logger.warning(msg=message)
    raise NoMatchingClusterError(message=message)


def reject_a_cluster_named_by_two_sites(*, clusters: list[ConfiguredCluster]) -> None:
    repeated: set[str] = repeated_api_urls(clusters=clusters)
    if repeated:
        raise DuplicateSitesError(message=f"more than one site names the same cluster: {sorted(repeated)}")


def repeated_api_urls(*, clusters: list[ConfiguredCluster]) -> set[str]:
    return repeated_values(values=[cluster.api_url for cluster in clusters])


def reject_clusters_that_cannot_share_a_crdb(*, clusters: list[ConfiguredCluster]) -> None:
    reject_mixed_networks(clusters=clusters)
    reject_repeated_clusters(clusters=clusters)
    reject_different_default_user_passwords(clusters=clusters)


def reject_mixed_networks(*, clusters: list[ConfiguredCluster]) -> None:
    networks: list[str] = sorted({cluster.network for cluster in clusters})
    match networks:
        case [] | [_]:
            return
        case _:
            raise MixedNetworksError(message=f"the sites are on more than one network: {networks}")


def reject_repeated_clusters(*, clusters: list[ConfiguredCluster]) -> None:
    repeated: set[str] = repeated_api_urls(clusters=clusters)
    if repeated:
        raise DuplicateSitesError(
            message=f"more than one site resolves to the same cluster: {sorted(repeated)}"
        )


def reject_different_default_user_passwords(*, clusters: list[ConfiguredCluster]) -> None:
    passwords: list[str] = list({cluster.default_user_password.get_secret_value() for cluster in clusters})
    match passwords:
        case [] | [_]:
            return
        case _:
            raise ConfigurationError(
                message="the clusters of one Active-Active database must have the same "
                f"default_user_password, and {[cluster.fqdn for cluster in clusters]} do not"
            )


def index_of_site(*, clusters: list[ConfiguredCluster], cluster: ConfiguredCluster) -> int:
    for index, site_cluster in enumerate(clusters):
        if site_cluster.api_url == cluster.api_url:
            return index
    raise InvalidRequestValueError(message=f"{cluster.fqdn} is not a site of this CRDB")
