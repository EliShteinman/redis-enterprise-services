from collections.abc import Callable

import pytest
from pydantic import BaseModel

from redis_enterprise_services.api.openapi.error_descriptions import describe_errors
from redis_enterprise_services.api.openapi.schema_fields import OpenApiSchema
from redis_enterprise_services.api.openapi.value_limits import add_redis_rules
from redis_enterprise_services.api.rejections.rejection_error import RejectionError
from redis_enterprise_services.exceptions.contract import OpenApiContractMismatchError
from redis_enterprise_services.operations.errors.public_error import PublicError
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec


def complete_schema() -> OpenApiSchema:
    return {
        "components": {
            "schemas": {
                DatabaseUserSpec.__name__: {"properties": {"password": {}, "acl_rule": {}}},
                PublicError.__name__: {"properties": {"code": {}, "kind": {}}},
                RejectionError.__name__: {"properties": {"code": {}, "kind": {}}},
            }
        },
        "paths": {},
    }


def redis_rules_shown(schema: OpenApiSchema) -> None:
    add_redis_rules(schema=schema)


def errors_described(schema: OpenApiSchema) -> None:
    describe_errors(schema=schema)


@pytest.mark.parametrize(
    argnames=("show_contract_details", "model"),
    argvalues=[
        pytest.param(redis_rules_shown, DatabaseUserSpec, id="database-user"),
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
