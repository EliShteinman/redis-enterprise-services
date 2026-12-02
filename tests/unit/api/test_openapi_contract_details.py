from collections.abc import Callable

import pytest
from pydantic import BaseModel

from redis_enterprise_services.api.openapi_contract_details import (
    OpenApiSchema,
    described_errors,
    with_redis_rules,
)
from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.consts.redis_rules import SHARDS_COUNT_MAX
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec, DatabaseUserSpec
from redis_enterprise_services.planning.spec.desired_user import DesiredUser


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
    with_redis_rules(schema=schema)


def errors_described(schema: OpenApiSchema) -> None:
    described_errors(schema=schema)


@pytest.mark.parametrize(
    argnames=("show_contract_details", "model"),
    argvalues=[
        pytest.param(redis_rules_shown, DatabaseUserSpec, id="database-user"),
        pytest.param(redis_rules_shown, DesiredUser, id="desired-user"),
        pytest.param(redis_rules_shown, NewDatabase, id="new-database"),
        pytest.param(redis_rules_shown, CrdbSpec, id="crdb"),
        pytest.param(errors_described, PublicError, id="public-error"),
        pytest.param(errors_described, RejectionError, id="rejection-error"),
    ],
)
def test_a_model_the_contract_details_are_shown_on_must_be_in_the_schema(
    show_contract_details: Callable[[OpenApiSchema], None], model: type[BaseModel]
) -> None:
    schema: OpenApiSchema = complete_schema()
    del schema["components"]["schemas"][model.__name__]

    with pytest.raises(expected_exception=OpenApiContractMismatchError):
        show_contract_details(schema)


def test_an_optional_integer_takes_its_limit_wherever_null_stands() -> None:
    schema: OpenApiSchema = complete_schema()
    shards_count: OpenApiSchema = schema["components"]["schemas"][NewDatabase.__name__]["properties"][
        "shards_count"
    ]
    shards_count["anyOf"] = [{"type": "null"}, {"type": "integer"}]

    redis_rules_shown(schema)

    assert shards_count["anyOf"][1]["maximum"] == SHARDS_COUNT_MAX
