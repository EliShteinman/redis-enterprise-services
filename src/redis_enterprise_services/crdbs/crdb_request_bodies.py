from urllib.parse import urlsplit

from redis_enterprise_services.cluster.models import ClusterTarget
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.dtos.cluster.crdb_bodies import (
    CrdbClusterCredentials,
    CrdbClusterInfo,
    CrdbCreationBody,
    CrdbInstanceAddition,
    CrdbInstanceInfo,
    CrdbInstanceRemoval,
    InstancesToRemove,
)
from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody


def crdb_creation_body(
    *,
    name: str,
    default_db_config: DatabaseCreationBody,
    members: list[ClusterTarget],
    settings: CrdbCreationSettings,
) -> CrdbCreationBody:
    return CrdbCreationBody(
        name=name,
        default_db_config=default_db_config,
        causal_consistency=settings.causal_consistency,
        encryption=settings.encryption,
        instances=[crdb_instance_info(member=member, compression=settings.compression) for member in members],
    )


def crdb_instance_info(*, member: ClusterTarget, compression: int) -> CrdbInstanceInfo:
    return CrdbInstanceInfo(
        compression=compression,
        cluster=CrdbClusterInfo(
            url=member.address.api_url,
            name=cluster_fqdn(api_url=member.address.api_url),
            credentials=CrdbClusterCredentials(
                username=member.credentials.username, password=member.credentials.password.get_secret_value()
            ),
        ),
    )


def cluster_fqdn(*, api_url: str) -> str:
    hostname: str | None = urlsplit(api_url).hostname
    return hostname if hostname else ""


def instance_addition_body(*, member: ClusterTarget, compression: int) -> CrdbInstanceAddition:
    return CrdbInstanceAddition(add_instances=[crdb_instance_info(member=member, compression=compression)])


def instance_removal_body(*, instance_id: int) -> CrdbInstanceRemoval:
    return CrdbInstanceRemoval(remove_instances=InstancesToRemove(instances=[instance_id]))


def forced_instance_removal_body(*, instance_id: int) -> CrdbInstanceRemoval:
    return CrdbInstanceRemoval(remove_instances=InstancesToRemove(instances=[instance_id], force_remove=True))
