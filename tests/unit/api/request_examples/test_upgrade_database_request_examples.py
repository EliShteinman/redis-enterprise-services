import pytest
from fastapi.openapi.models import Example

from redis_enterprise_services.api.request_examples.upgrade_database_request_examples import (
    UPGRADE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.update.requests.upgrade_database_request import (
    UpgradeDatabaseRequest,
)


@pytest.mark.parametrize(
    argnames="example",
    argvalues=[pytest.param(example, id=name) for name, example in UPGRADE_DATABASE_REQUEST_EXAMPLES.items()],
)
def test_every_request_example_is_a_valid_request(example: Example) -> None:
    UpgradeDatabaseRequest.model_validate(obj=example.get("value"))
