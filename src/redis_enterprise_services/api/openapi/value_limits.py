import re

from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema, field_schema, typed_schema
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.consts.openapi import INTEGER_TYPE, STRING_TYPE
from redis_enterprise_services.consts.redis_rules import (
    ACL_RULE_REGEX,
    ACL_WORD_SEPARATOR,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.update.requests.update_crdb_password_request import UpdateCrdbPasswordRequest
from redis_enterprise_services.update.requests.update_database_password_request import (
    UpdateDatabasePasswordRequest,
)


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


def add_request_limits(*, schema: OpenApiSchema, limits: RequestLimitsSettings) -> None:
    for model in (DatabaseUserSpec, DesiredUser):
        acl_rule: OpenApiSchema = field_schema(schema=schema, model=model, field="acl_rule")
        acl_rule["maxLength"] = limits.acl_rule_max_length
        acl_rule["allOf"] = [{"pattern": allowed_characters_pattern(symbols=limits.acl_rule_symbols)}]
        acl_rule["description"] = (
            f"{acl_rule['description']} The configured symbols: {limits.acl_rule_symbols}"
        )
    for model in (UpdateDatabasePasswordRequest, UpdateCrdbPasswordRequest):
        password: OpenApiSchema = field_schema(schema=schema, model=model, field="password")
        password["minLength"] = PASSWORD_MIN_LENGTH
        password["maxLength"] = limits.default_user_password_max_length
    maximum_by_field: dict[str, int] = {
        "memory_size": limits.memory_size_max,
        "shards_count": limits.shards_count_max,
    }
    for model in (NewDatabase, DatabaseChanges, CrdbChanges):
        for field, maximum in maximum_by_field.items():
            typed_schema(schema=schema, model=model, field=field, json_type=INTEGER_TYPE)["maximum"] = maximum


def allowed_characters_pattern(*, symbols: str) -> str:
    escaped_symbols: str = re.sub(pattern=r"([\\\]^-])", repl=r"\\\1", string=symbols)
    return f"^[A-Za-z0-9{ACL_WORD_SEPARATOR}{escaped_symbols}]+$"
