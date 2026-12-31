from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema, field_schema, typed_schema
from redis_enterprise_services.consts.openapi import STRING_TYPE
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser


def add_redis_rules(*, schema: OpenApiSchema) -> None:
    add_password_lengths(password=field_schema(schema=schema, model=DatabaseUserSpec, field="password"))
    field_schema(schema=schema, model=DatabaseUserSpec, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern
    add_password_lengths(
        password=typed_schema(schema=schema, model=DesiredUser, field="password", json_type=STRING_TYPE)
    )
    field_schema(schema=schema, model=DesiredUser, field="acl_rule")["pattern"] = ACL_RULE_REGEX.pattern


def add_password_lengths(*, password: OpenApiSchema) -> None:
    password["minLength"] = PASSWORD_MIN_LENGTH
    password["maxLength"] = PASSWORD_MAX_LENGTH
