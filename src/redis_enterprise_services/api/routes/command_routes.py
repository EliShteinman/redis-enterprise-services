from fastapi import APIRouter

from redis_enterprise_services.api.app_state_dependencies import (
    crdb_creation_from_app_state,
    crdb_deletion_from_app_state,
    crdb_permissions_update_from_app_state,
    database_creation_from_app_state,
    database_deletion_from_app_state,
    database_permissions_update_from_app_state,
)
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    CRDB_CREATION_ROUTE_REJECTION_RESPONSES,
    CRDB_DELETION_ROUTE_REJECTION_RESPONSES,
    CRDB_PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
    CREATION_ROUTE_REJECTION_RESPONSES,
    DELETION_ROUTE_REJECTION_RESPONSES,
    PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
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
from redis_enterprise_services.api.request_examples.update_crdb_permissions_request_examples import (
    UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.request_examples.update_database_permissions_request_examples import (
    UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
)
from redis_enterprise_services.api.routes.command_router import command_router
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)

COMMAND_ROUTERS: list[APIRouter] = [
    command_router(
        path="/v1/databases/create",
        endpoint_name="start_database_creation_once",
        request_type=CreateDatabaseRequest,
        request_examples=CREATE_DATABASE_REQUEST_EXAMPLES,
        rejection_responses=CREATION_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=database_creation_from_app_state,
    ),
    command_router(
        path="/v1/crdbs/create",
        endpoint_name="start_crdb_creation_once",
        request_type=CreateCrdbRequest,
        request_examples=CREATE_CRDB_REQUEST_EXAMPLES,
        rejection_responses=CRDB_CREATION_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=crdb_creation_from_app_state,
    ),
    command_router(
        path="/v1/databases/delete",
        endpoint_name="start_database_deletion_once",
        request_type=DeleteDatabaseRequest,
        request_examples=DELETE_DATABASE_REQUEST_EXAMPLES,
        rejection_responses=DELETION_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=database_deletion_from_app_state,
    ),
    command_router(
        path="/v1/crdbs/delete",
        endpoint_name="start_crdb_deletion_once",
        request_type=DeleteCrdbRequest,
        request_examples=DELETE_CRDB_REQUEST_EXAMPLES,
        rejection_responses=CRDB_DELETION_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=crdb_deletion_from_app_state,
    ),
    command_router(
        path="/v1/databases/permissions/update",
        endpoint_name="start_database_permissions_update_once",
        request_type=UpdateDatabasePermissionsRequest,
        request_examples=UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES,
        rejection_responses=PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=database_permissions_update_from_app_state,
    ),
    command_router(
        path="/v1/crdbs/permissions/update",
        endpoint_name="start_crdb_permissions_update_once",
        request_type=UpdateCrdbPermissionsRequest,
        request_examples=UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES,
        rejection_responses=CRDB_PERMISSIONS_UPDATE_ROUTE_REJECTION_RESPONSES,
        starter_from_app_state=crdb_permissions_update_from_app_state,
    ),
]
