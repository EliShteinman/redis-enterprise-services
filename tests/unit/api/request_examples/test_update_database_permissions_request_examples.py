import pytest
from fastapi.openapi.models import Example

from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)


@pytest.mark.parametrize(
    argnames="example",
    argvalues=[
        pytest.param(example, id=name)
        for name, example in UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES.items()
    ],
)
def test_every_request_example_is_a_valid_request(example: Example) -> None:
    UpdateDatabasePermissionsRequest.model_validate(obj=example.get("value"))
