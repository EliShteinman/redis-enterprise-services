from typing import Annotated

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_forced_site_removal_from_app_state,
    crdb_site_addition_from_app_state,
    crdb_site_purge_from_app_state,
    crdb_site_removal_from_app_state,
)
from redis_enterprise_services.api.request_examples.add_crdb_site_request_examples import (
    ADD_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.force_remove_crdb_site_request_examples import (
    FORCE_REMOVE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.purge_crdb_site_request_examples import (
    PURGE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.remove_crdb_site_request_examples import (
    REMOVE_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import AcceptedOperation
from redis_enterprise_services.api.routes.commands.command_router import command_router, start_once
from redis_enterprise_services.consts.api_paths import (
    CRDB_FORCED_SITE_REMOVAL_PATH,
    CRDB_SITE_ADDITION_PATH,
    CRDB_SITE_PURGE_PATH,
    CRDB_SITE_REMOVAL_PATH,
)
from redis_enterprise_services.enums.route_group import RouteGroup
from redis_enterprise_services.site_change.crdb_forced_site_removal import CrdbForcedSiteRemovalStarter
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.crdb_site_purge import CrdbSitePurgeStarter
from redis_enterprise_services.site_change.crdb_site_removal import CrdbSiteRemovalStarter
from redis_enterprise_services.site_change.requests.add_crdb_site_request import AddCrdbSiteRequest
from redis_enterprise_services.site_change.requests.force_remove_crdb_site_request import (
    ForceRemoveCrdbSiteRequest,
)
from redis_enterprise_services.site_change.requests.purge_crdb_site_request import PurgeCrdbSiteRequest
from redis_enterprise_services.site_change.requests.remove_crdb_site_request import RemoveCrdbSiteRequest


def start_crdb_site_addition_once(
    request: Annotated[AddCrdbSiteRequest, Body(openapi_examples=ADD_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSiteAdditionStarter, Depends(dependency=crdb_site_addition_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_site_removal_once(
    request: Annotated[RemoveCrdbSiteRequest, Body(openapi_examples=REMOVE_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSiteRemovalStarter, Depends(dependency=crdb_site_removal_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_forced_site_removal_once(
    request: Annotated[
        ForceRemoveCrdbSiteRequest, Body(openapi_examples=FORCE_REMOVE_CRDB_SITE_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        CrdbForcedSiteRemovalStarter, Depends(dependency=crdb_forced_site_removal_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_site_purge_once(
    request: Annotated[PurgeCrdbSiteRequest, Body(openapi_examples=PURGE_CRDB_SITE_REQUEST_EXAMPLES)],
    starter: Annotated[CrdbSitePurgeStarter, Depends(dependency=crdb_site_purge_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


SITE_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_SITE_ADDITION_PATH,
        endpoint=start_crdb_site_addition_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_SITE_REMOVAL_PATH,
        endpoint=start_crdb_site_removal_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_FORCED_SITE_REMOVAL_PATH,
        endpoint=start_crdb_forced_site_removal_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_SITE_PURGE_PATH,
        endpoint=start_crdb_site_purge_once,
    ),
]
