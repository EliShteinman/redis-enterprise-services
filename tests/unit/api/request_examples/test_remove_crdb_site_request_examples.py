import pytest
from fastapi.openapi.models import Example

from redis_enterprise_services.api.request_examples.remove_crdb_site_request_examples import (
    REMOVE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest


@pytest.mark.parametrize(
    argnames="example",
    argvalues=[pytest.param(example, id=name) for name, example in REMOVE_CRDB_SITE_REQUEST_EXAMPLES.items()],
)
def test_every_request_example_is_a_valid_request(example: Example) -> None:
    RemoveCrdbSiteRequest.model_validate(obj=example.get("value"))
