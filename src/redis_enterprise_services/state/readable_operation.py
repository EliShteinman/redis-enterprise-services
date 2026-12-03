from pydantic import ValidationError

from redis_enterprise_services.exceptions.operation import UnreadableOperationRecordError
from redis_enterprise_services.operations.operation import Operation


def readable_operation(*, trace_id: str, stored_json: str) -> Operation:
    try:
        return Operation.model_validate_json(json_data=stored_json)
    except ValidationError as error:
        raise UnreadableOperationRecordError(
            message=f"the record of operation {trace_id} cannot be read"
        ) from error
