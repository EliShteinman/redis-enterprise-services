from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import crdb_site_addition_from_app_state
from redis_enterprise_services.api.request_examples.add_crdb_site_request_examples import (
    ADD_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import CRDB_SITE_ADDITION_PATH
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.requests.add_crdb_site_request import AddCrdbSiteRequest


def start_crdb_site_addition_once(
    request: Annotated[AddCrdbSiteRequest, Body(openapi_examples=ADD_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSiteAdditionStarter, Depends(dependency=crdb_site_addition_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


SITE_ROUTERS: list[APIRouter] = [
    command_router(
        path=CRDB_SITE_ADDITION_PATH,
        endpoint=start_crdb_site_addition_once,
    ),
]
