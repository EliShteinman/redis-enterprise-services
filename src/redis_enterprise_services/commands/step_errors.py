from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.saga.contract.saga_record import StepError


def public_code_and_message(*, errors: ErrorSettings, error: StepError | None) -> str | None:
    if error is None:
        return None
    return f"{errors.public_code_of(internal_code=error.code)}: {error.message}"
