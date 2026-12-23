from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from redis_enterprise_services.api.app_state_dependencies import operation_store_from_app_state
from redis_enterprise_services.api.rejections.rejection_openapi_responses import (
    OPERATION_ROUTE_REJECTION_RESPONSES,
)
from redis_enterprise_services.api.tracing import checked_trace_id, require_traceparent
from redis_enterprise_services.consts.api_paths import OPERATION_PATH
from redis_enterprise_services.enums.route_group import RouteGroup
from redis_enterprise_services.exceptions.operation import OperationNotFoundError
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore

router: APIRouter = APIRouter(
    tags=[RouteGroup.OPERATIONS],
    dependencies=[Depends(dependency=require_traceparent)],
    responses=OPERATION_ROUTE_REJECTION_RESPONSES,
)


@router.get(path=OPERATION_PATH, response_model=Operation)
def get_operation(
    trace_id: Annotated[str, Depends(dependency=checked_trace_id)],
    operation_store: Annotated[OperationStore, Depends(dependency=operation_store_from_app_state)],
) -> JSONResponse:
    operation: Operation | None = operation_store.find(trace_id=trace_id)
    if not operation:
        raise OperationNotFoundError(message=f"operation {trace_id} is not known")
    return JSONResponse(content=operation.model_dump(mode="json", serialize_as_any=True))
