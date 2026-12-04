from string import Formatter
from typing import Annotated, ClassVar

from pydantic import AfterValidator

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.consts.redis_rules import NAME_SEPARATOR
from redis_enterprise_services.enums.cluster import RoleManagement

NAME_PLACEHOLDERS: frozenset[str] = frozenset({"database", "user"})
JOINED_PLACEHOLDERS: str = f"{{database}}{NAME_SEPARATOR}{{user}}"


def template_placeholders(*, template: str) -> frozenset[str]:
    return frozenset(field for _, field, _, _ in Formatter().parse(template) if field is not None)


def reject_template_without_database_user_placeholders(template: str) -> str:
    if template_placeholders(template=template) != NAME_PLACEHOLDERS:
        raise ValueError(f"{template} must use exactly the placeholders {sorted(NAME_PLACEHOLDERS)}")
    if JOINED_PLACEHOLDERS not in template:
        raise ValueError(f"{template} must join the placeholders as {JOINED_PLACEHOLDERS}")
    return template


type NameTemplate = Annotated[str, AfterValidator(reject_template_without_database_user_placeholders)]


class UserResourcesSettings(TopicSettings):
    section: ClassVar[str] = "user_resources"
    model_config = topic_config(section=section)

    acl_name_template: NameTemplate = "{database}-{user}-acl"
    role_name_template: NameTemplate = "{database}-{user}-role"
    role_management: RoleManagement = RoleManagement.DB_VIEWER
