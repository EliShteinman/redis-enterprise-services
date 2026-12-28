from pydantic import BaseModel, SecretStr, ValidationError

from redis_enterprise_services.config.clusters.tree_entries import LevelValues
from redis_enterprise_services.config.field_types import Port


class ClusterAccess(BaseModel):
    username: str
    password: SecretStr
    default_user_password: SecretStr
    api_port: Port = 9443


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
