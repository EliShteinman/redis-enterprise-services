from urllib.parse import urlsplit

from pydantic import JsonValue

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


def crdb_creation_body(
    *,
    name: str,
    default_db_config: dict[str, JsonValue],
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
            name=urlsplit(member.address.api_url).hostname or "",
            credentials=CrdbClusterCredentials(
                username=member.credentials.username, password=member.credentials.password.get_secret_value()
            ),
        ),
    )


def instance_addition_body(*, member: ClusterTarget, compression: int) -> CrdbInstanceAddition:
    return CrdbInstanceAddition(add_instances=[crdb_instance_info(member=member, compression=compression)])


def instance_removal_body(*, instance_id: int) -> CrdbInstanceRemoval:
    return CrdbInstanceRemoval(remove_instances=InstancesToRemove(instances=[instance_id]))
