import pytest
from fastapi.openapi.models import Example

from redis_enterprise_services.api.request_examples.force_remove_crdb_site_request_examples import (
    FORCE_REMOVE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.site_change.requests.force_remove_crdb_site_request import (
    ForceRemoveCrdbSiteRequest,
)


@pytest.mark.parametrize(
    argnames="example",
    argvalues=[
        pytest.param(example, id=name) for name, example in FORCE_REMOVE_CRDB_SITE_REQUEST_EXAMPLES.items()
    ],
)
def test_every_request_example_is_a_valid_request(example: Example) -> None:
    ForceRemoveCrdbSiteRequest.model_validate(obj=example.get("value"))
