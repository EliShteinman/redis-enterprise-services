from collections.abc import Callable

import pytest
from pydantic import BaseModel

from redis_enterprise_services.api.openapi_from_config import (
    OpenApiSchema,
    described_errors,
    described_route_rejections,
    with_redis_rules,
)
from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.config.redis_api.redis_rules_settings import RedisRulesSettings
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser

MISSING_PATH: str = "/v1/not-a-route"


def complete_schema() -> OpenApiSchema:
    return {
        "components": {
            "schemas": {
                DatabaseUserSpec.__name__: {"properties": {"password": {}, "acl_rule": {}}},
                DesiredUser.__name__: {
                    "properties": {
                        "password": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                        "acl_rule": {},
                    }
                },
                CrdbSpec.__name__: {
                    "properties": {"compression": {"anyOf": [{"type": "integer"}, {"type": "null"}]}}
                },
                NewDatabase.__name__: {
                    "properties": {"shards_count": {"anyOf": [{"type": "integer"}, {"type": "null"}]}}
                },
                PublicError.__name__: {"properties": {"code": {}, "kind": {}}},
                RejectionError.__name__: {"properties": {"code": {}, "kind": {}}},
            }
        },
        "paths": {},
    }


def redis_rules_shown(schema: OpenApiSchema) -> None:
    with_redis_rules(schema=schema, rules=RedisRulesSettings.load())


def errors_described(schema: OpenApiSchema) -> None:
    described_errors(schema=schema, errors=ErrorSettings.load())


@pytest.mark.parametrize(
    argnames=("show_config", "model"),
    argvalues=[
        pytest.param(redis_rules_shown, DatabaseUserSpec, id="database-user"),
        pytest.param(redis_rules_shown, DesiredUser, id="desired-user"),
        pytest.param(redis_rules_shown, NewDatabase, id="new-database"),
        pytest.param(redis_rules_shown, CrdbSpec, id="crdb"),
        pytest.param(errors_described, PublicError, id="public-error"),
        pytest.param(errors_described, RejectionError, id="rejection-error"),
    ],
)
def test_a_model_the_config_is_shown_on_must_be_in_the_schema(
    show_config: Callable[[OpenApiSchema], None], model: type[BaseModel]
) -> None:
    schema: OpenApiSchema = complete_schema()
    del schema["components"]["schemas"][model.__name__]

    with pytest.raises(expected_exception=ConfigurationError):
        show_config(schema)


def test_a_route_text_for_a_path_that_is_not_a_route_is_refused() -> None:
    errors: ErrorSettings = ErrorSettings.load()
    errors_with_a_missing_path: ErrorSettings = errors.model_copy(
        update={
            "descriptions": errors.descriptions.model_copy(
                update={"route_rejections": {MISSING_PATH: {422: "refused"}}}
            )
        }
    )

    with pytest.raises(expected_exception=ConfigurationError):
        described_route_rejections(schema=complete_schema(), errors=errors_with_a_missing_path)


def test_an_optional_integer_takes_its_limit_wherever_null_stands() -> None:
    schema: OpenApiSchema = complete_schema()
    shards_count: OpenApiSchema = schema["components"]["schemas"][NewDatabase.__name__]["properties"][
        "shards_count"
    ]
    shards_count["anyOf"] = [{"type": "null"}, {"type": "integer"}]

    redis_rules_shown(schema)

    assert shards_count["anyOf"][1]["maximum"] == RedisRulesSettings.load().shards_count_max
