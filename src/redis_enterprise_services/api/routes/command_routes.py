from collections.abc import Callable
from http import HTTPMethod, HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_creation_from_app_state,
    crdb_deletion_from_app_state,
    crdb_forced_site_removal_from_app_state,
    crdb_password_update_from_app_state,
    crdb_permissions_update_from_app_state,
    crdb_settings_update_from_app_state,
    crdb_site_addition_from_app_state,
    crdb_site_purge_from_app_state,
    crdb_site_removal_from_app_state,
    crdb_upgrade_from_app_state,
    database_creation_from_app_state,
    database_deletion_from_app_state,
    database_password_update_from_app_state,
    database_permissions_update_from_app_state,
    database_settings_update_from_app_state,
    database_upgrade_from_app_state,
)
from redis_enterprise_services.api.rejections.rejection_openapi_responses import COMMAND_REJECTION_RESPONSES
from redis_enterprise_services.api.request_examples.add_crdb_site_request_examples import (
    ADD_CRDB_SITE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.create_crdb_request_examples import (
    CREATE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.create_database_request_examples import (
    CREATE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.delete_crdb_request_examples import (
    DELETE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.delete_database_request_examples import (
    DELETE_DATABASE_REQUEST_EXAMPLES,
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
from redis_enterprise_services.api.request_examples.update_crdb_password_request_examples import (
    UPDATE_CRDB_PASSWORD_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_crdb_permissions_request_examples import (
    UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_crdb_settings_request_examples import (
    UPDATE_CRDB_SETTINGS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_password_request_examples import (
    UPDATE_DATABASE_PASSWORD_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_settings_request_examples import (
    UPDATE_DATABASE_SETTINGS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.upgrade_crdb_request_examples import (
    UPGRADE_CRDB_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.upgrade_database_request_examples import (
    UPGRADE_DATABASE_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.accepted_operation import (
    ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    AcceptedOperation,
)
from redis_enterprise_services.api.routes.command_route import CommandRoute
from redis_enterprise_services.api.tracing import require_traceparent
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.consts.api_paths import (
    CRDB_CREATION_PATH,
    CRDB_DEFAULT_USER_UPDATE_PATH,
    CRDB_DELETION_PATH,
    CRDB_FORCED_SITE_REMOVAL_PATH,
    CRDB_PERMISSIONS_UPDATE_PATH,
    CRDB_SETTINGS_UPDATE_PATH,
    CRDB_SITE_ADDITION_PATH,
    CRDB_SITE_PURGE_PATH,
    CRDB_SITE_REMOVAL_PATH,
    CRDB_UPGRADE_PATH,
    DATABASE_CREATION_PATH,
    DATABASE_DEFAULT_USER_UPDATE_PATH,
    DATABASE_DELETION_PATH,
    DATABASE_PERMISSIONS_UPDATE_PATH,
    DATABASE_SETTINGS_UPDATE_PATH,
    DATABASE_UPGRADE_PATH,
)
from redis_enterprise_services.creation.active_active_creation import ActiveActiveDatabaseCreation
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.creation.single_site_creation import SingleSiteDatabaseCreation
from redis_enterprise_services.deletion.active_active_deletion import ActiveActiveDatabaseDeletion
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.deletion.single_site_deletion import SingleSiteDatabaseDeletion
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
from redis_enterprise_services.telemetry.trace_id import current_trace_id
from redis_enterprise_services.update.active_active_password_update import (
    CrdbPasswordUpdate,
)
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.active_active_settings_update import ActiveActiveDatabaseSettingsUpdate
from redis_enterprise_services.update.active_active_upgrade import ActiveActiveDatabaseUpgrade
from redis_enterprise_services.update.requests.update_crdb_password_request import (
    UpdateCrdbPasswordRequest,
)
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)
from redis_enterprise_services.update.requests.update_crdb_settings_request import UpdateCrdbSettingsRequest
from redis_enterprise_services.update.requests.update_database_password_request import (
    UpdateDatabasePasswordRequest,
)
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)
from redis_enterprise_services.update.requests.update_database_settings_request import (
    UpdateDatabaseSettingsRequest,
)
from redis_enterprise_services.update.requests.upgrade_crdb_request import UpgradeCrdbRequest
from redis_enterprise_services.update.requests.upgrade_database_request import UpgradeDatabaseRequest
from redis_enterprise_services.update.single_site_password_update import (
    SingleSiteDatabasePasswordUpdate,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
)
from redis_enterprise_services.update.single_site_settings_update import SingleSiteDatabaseSettingsUpdate
from redis_enterprise_services.update.single_site_upgrade import SingleSiteDatabaseUpgrade


def start_once[TRequest](*, starter: CommandStarter[TRequest, Any], request: TRequest) -> AcceptedOperation:
    trace_id: str = current_trace_id()
    starter.start_once(trace_id=trace_id, request=request)
    return AcceptedOperation(trace_id=trace_id)


def start_database_creation_once(
    request: Annotated[CreateDatabaseRequest, Body(openapi_examples=CREATE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseCreation, Depends(dependency=database_creation_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_creation_once(
    request: Annotated[CreateCrdbRequest, Body(openapi_examples=CREATE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseCreation, Depends(dependency=crdb_creation_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_deletion_once(
    request: Annotated[DeleteDatabaseRequest, Body(openapi_examples=DELETE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseDeletion, Depends(dependency=database_deletion_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_deletion_once(
    request: Annotated[DeleteCrdbRequest, Body(openapi_examples=DELETE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseDeletion, Depends(dependency=crdb_deletion_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_permissions_update_once(
    request: Annotated[
        UpdateDatabasePermissionsRequest, Body(openapi_examples=UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        SingleSiteDatabasePermissionsUpdate, Depends(dependency=database_permissions_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_permissions_update_once(
    request: Annotated[
        UpdateCrdbPermissionsRequest, Body(openapi_examples=UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        ActiveActiveDatabasePermissionsUpdate, Depends(dependency=crdb_permissions_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_settings_update_once(
    request: Annotated[
        UpdateDatabaseSettingsRequest, Body(openapi_examples=UPDATE_DATABASE_SETTINGS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        SingleSiteDatabaseSettingsUpdate, Depends(dependency=database_settings_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_settings_update_once(
    request: Annotated[
        UpdateCrdbSettingsRequest, Body(openapi_examples=UPDATE_CRDB_SETTINGS_REQUEST_EXAMPLES)
    ],
    starter: Annotated[
        ActiveActiveDatabaseSettingsUpdate, Depends(dependency=crdb_settings_update_from_app_state)
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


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


def start_database_upgrade_once(
    request: Annotated[UpgradeDatabaseRequest, Body(openapi_examples=UPGRADE_DATABASE_REQUEST_EXAMPLES)],
    starter: Annotated[SingleSiteDatabaseUpgrade, Depends(dependency=database_upgrade_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_upgrade_once(
    request: Annotated[UpgradeCrdbRequest, Body(openapi_examples=UPGRADE_CRDB_REQUEST_EXAMPLES)],
    starter: Annotated[ActiveActiveDatabaseUpgrade, Depends(dependency=crdb_upgrade_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_database_password_update_once(
    request: Annotated[
        UpdateDatabasePasswordRequest,
        Body(openapi_examples=UPDATE_DATABASE_PASSWORD_REQUEST_EXAMPLES),
    ],
    starter: Annotated[
        SingleSiteDatabasePasswordUpdate,
        Depends(dependency=database_password_update_from_app_state),
    ],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def start_crdb_password_update_once(
    request: Annotated[
        UpdateCrdbPasswordRequest,
        Body(openapi_examples=UPDATE_CRDB_PASSWORD_REQUEST_EXAMPLES),
    ],
    starter: Annotated[CrdbPasswordUpdate, Depends(dependency=crdb_password_update_from_app_state)],
) -> AcceptedOperation:
    return start_once(starter=starter, request=request)


def command_router(*, group: RouteGroup, path: str, endpoint: Callable[..., AcceptedOperation]) -> APIRouter:
    router: APIRouter = APIRouter(
        route_class=CommandRoute,
        tags=[group],
        dependencies=[Depends(dependency=require_traceparent)],
        responses=COMMAND_REJECTION_RESPONSES,
    )
    router.add_api_route(
        path=path,
        endpoint=endpoint,
        methods=[HTTPMethod.POST],
        status_code=HTTPStatus.ACCEPTED,
        response_model=AcceptedOperation,
        responses=ACCEPTED_OPERATION_OPENAPI_RESPONSE,
    )
    return router


COMMAND_ROUTERS: list[APIRouter] = [
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_CREATION_PATH,
        endpoint=start_database_creation_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_CREATION_PATH,
        endpoint=start_crdb_creation_once,
    ),
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_DELETION_PATH,
        endpoint=start_database_deletion_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_DELETION_PATH,
        endpoint=start_crdb_deletion_once,
    ),
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_PERMISSIONS_UPDATE_PATH,
        endpoint=start_database_permissions_update_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_PERMISSIONS_UPDATE_PATH,
        endpoint=start_crdb_permissions_update_once,
    ),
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
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_SETTINGS_UPDATE_PATH,
        endpoint=start_database_settings_update_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_SETTINGS_UPDATE_PATH,
        endpoint=start_crdb_settings_update_once,
    ),
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_UPGRADE_PATH,
        endpoint=start_database_upgrade_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_UPGRADE_PATH,
        endpoint=start_crdb_upgrade_once,
    ),
    command_router(
        group=RouteGroup.DATABASES,
        path=DATABASE_DEFAULT_USER_UPDATE_PATH,
        endpoint=start_database_password_update_once,
    ),
    command_router(
        group=RouteGroup.CRDBS,
        path=CRDB_DEFAULT_USER_UPDATE_PATH,
        endpoint=start_crdb_password_update_once,
    ),
]
