import pytest
from fastapi.openapi.models import Example

from redis_enterprise_services.api.request_examples.upgrade_crdb_request_examples import (
    UPGRADE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.update.requests.upgrade_crdb_request import (
    UpgradeCrdbRequest,
)


@pytest.mark.parametrize(
    argnames="example",
    argvalues=[pytest.param(example, id=name) for name, example in UPGRADE_CRDB_REQUEST_EXAMPLES.items()],
)
def test_every_request_example_is_a_valid_request(example: Example) -> None:
    UpgradeCrdbRequest.model_validate(obj=example.get("value"))
