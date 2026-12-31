import json

from fastapi import FastAPI
from fastapi.requests import HTTPConnection
from starlette.authentication import AuthenticationError

from redis_enterprise_services.api.authentication.unauthenticated_rejection import reject_unauthenticated
from redis_enterprise_services.composition.app import create_app
from redis_enterprise_services.consts.api_paths import DATABASE_CREATION_PATH


def rejected_body_keys(*, method: str, path: str) -> list[str]:
    app: FastAPI = create_app()
    connection: HTTPConnection = HTTPConnection(
        scope={"type": "http", "method": method, "path": path, "headers": [], "app": app}
    )
    return sorted(json.loads(bytes(reject_unauthenticated(connection, AuthenticationError("none")).body)))


def test_a_command_without_credentials_is_answered_as_a_rejected_operation() -> None:
    assert rejected_body_keys(method="POST", path=DATABASE_CREATION_PATH) == [
        "database",
        "error",
        "status",
        "trace_id",
    ]


def test_an_unknown_path_without_credentials_has_no_operation_status() -> None:
    assert rejected_body_keys(method="GET", path="/unknown") == ["error", "trace_id"]
