from http import HTTPStatus

from redis_enterprise_services.consts.api_paths import DATABASE_CREATION_PATH, OPERATION_PATH

CODE_DESCRIPTION: str = "What kind of failure: {meanings}."
PUBLIC_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. Every requires_manual_intervention is needs_investigation. "
    "A kind added later should be read as needs_investigation."
)
REJECTION_KIND_DESCRIPTION: str = (
    "What to do with it: {kinds}. A kind added later should be read as needs_investigation."
)
UNAUTHENTICATED_DESCRIPTION: str = (
    "unauthenticated: the Authorization header is missing, malformed or holds other credentials. "
    "The answer does not say which part is wrong."
)
ROUTE_REJECTION_DESCRIPTIONS: dict[str, dict[HTTPStatus, str]] = {
    DATABASE_CREATION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The request does not match the contract, the traceparent header is missing or "
            "malformed, a name breaks the naming rules, or the target has no configured cluster."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "configuration_error (the service configuration cannot serve the request; the message"
            " says what is missing) or internal_error (a fixed message; the details are in the "
            "service log, by trace_id)."
        ),
    },
    OPERATION_PATH: {
        HTTPStatus.UNAUTHORIZED: UNAUTHENTICATED_DESCRIPTION,
        HTTPStatus.NOT_FOUND: "The trace_id is not known, or its result has expired.",
        HTTPStatus.UNPROCESSABLE_CONTENT: (
            "The traceparent header is missing or malformed, or the trace_id is not 32 lowercase "
            "hex characters, or it is all zeros."
        ),
        HTTPStatus.INTERNAL_SERVER_ERROR: (
            "internal_error (a fixed message; the details are in the service log, by trace_id)."
        ),
    },
}
