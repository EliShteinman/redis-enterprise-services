from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema, field_schema
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec


def add_redis_rules(*, schema: OpenApiSchema) -> None:
    password: OpenApiSchema = field_schema(schema=schema, model=DatabaseUserSpec, field="password")
    password["minLength"] = PASSWORD_MIN_LENGTH
    password["maxLength"] = PASSWORD_MAX_LENGTH
    field_schema(schema=schema, model=DatabaseUserSpec, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern
