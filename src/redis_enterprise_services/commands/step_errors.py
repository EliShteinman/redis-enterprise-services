from redis_enterprise_services.operations.errors.public_errors import public_code_of
from redis_enterprise_services.saga.contract.saga_record import StepError


def public_code_and_message(*, error: StepError | None) -> str | None:
    if error is None:
        return None
    return f"{public_code_of(internal_code=error.code)}: {error.message}"
