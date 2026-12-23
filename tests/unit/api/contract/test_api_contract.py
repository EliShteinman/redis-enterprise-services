import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from http import HTTPStatus
from typing import Any
from unittest.mock import Mock

import pytest
import schemathesis
from fastapi import FastAPI
from redis import Redis
from schemathesis import Case
from schemathesis.checks import positive_data_acceptance
from schemathesis.core.transport import Response
from schemathesis.pytest.lazy import LazySchema
from schemathesis.schemas import BaseSchema
from starlette.types import Message, Scope

from redis_enterprise_services.api.app_state_dependencies import operation_store_from_app_state
from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.composition import background_wiring, state_wiring
from redis_enterprise_services.composition.app import create_app
from redis_enterprise_services.consts.api_paths import DOCS_PATH, OPENAPI_PATH, OPERATION_PATH
from redis_enterprise_services.consts.authentication import BASIC_CHALLENGE, WWW_AUTHENTICATE_HEADER
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore

LIVENESS_PATH: str = "/health"
TRACEPARENT: dict[str, str] = {"traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"}
TRACE_ID: dict[str, str] = {"trace_id": "4bf92f3577b34da6a3ce929d0e0e4736"}


@asynccontextmanager
async def without_background_work(_app: FastAPI) -> AsyncGenerator[None]:
    yield


def running_operation(*, trace_id: str) -> Operation:
    return Operation(trace_id=trace_id)


def idle_task_runner(**_settings: object) -> Mock:
    return Mock(spec=ThreadPoolTaskRunner)


@pytest.fixture
def empty_state_redis() -> Mock:
    redis: Mock = Mock(spec=Redis)
    redis.get.return_value = None
    redis.register_script.return_value = Mock(return_value=None)
    return redis


@pytest.fixture
def app_without_backends(monkeypatch: pytest.MonkeyPatch, empty_state_redis: Mock) -> FastAPI:
    def state_redis(**_settings: object) -> Mock:
        return empty_state_redis

    monkeypatch.setattr(state_wiring, "build_redis_client", state_redis)
    monkeypatch.setattr(background_wiring, "ThreadPoolTaskRunner", idle_task_runner)
    app: FastAPI = create_app()
    app.router.lifespan_context = without_background_work
    operation_store: Mock = Mock(spec=OperationStore)
    operation_store.find.side_effect = running_operation
    app.dependency_overrides[operation_store_from_app_state] = lambda: operation_store
    return app


@pytest.fixture
def api_schema(app_without_backends: FastAPI) -> BaseSchema:
    return schemathesis.openapi.from_asgi(OPENAPI_PATH, app_without_backends)


api: LazySchema = schemathesis.pytest.from_fixture("api_schema")


@api.parametrize()  # pyright: ignore[reportUntypedFunctionDecorator, reportUnknownMemberType]
def test_every_route_answers_as_its_contract_says(
    case: Case[Any], caller_credentials: dict[str, str]
) -> None:
    case.call_and_validate(  # pyright: ignore[reportUnknownMemberType]
        headers=caller_credentials, excluded_checks=[positive_data_acceptance]
    )


def call_without_credentials(*, api_schema: BaseSchema, path: str, case: dict[str, Any]) -> Response:
    return api_schema[path]["GET"].Case(**case).call()  # pyright: ignore[reportUnknownMemberType]


def test_a_query_without_credentials_is_refused_with_the_basic_challenge(api_schema: BaseSchema) -> None:
    response: Response = call_without_credentials(
        api_schema=api_schema,
        path=OPERATION_PATH,
        case={"headers": TRACEPARENT, "path_parameters": TRACE_ID},
    )

    assert (response.status_code, response.headers[WWW_AUTHENTICATE_HEADER.lower()]) == (
        HTTPStatus.UNAUTHORIZED,
        [BASIC_CHALLENGE],
    )


def test_a_refused_query_carries_the_trace_id_of_the_call(api_schema: BaseSchema) -> None:
    response: Response = call_without_credentials(
        api_schema=api_schema,
        path=OPERATION_PATH,
        case={"headers": TRACEPARENT, "path_parameters": TRACE_ID},
    )

    assert response.json()["trace_id"] == TRACE_ID["trace_id"]


def test_every_route_is_in_exactly_one_described_group(app_without_backends: FastAPI) -> None:
    schema: dict[str, Any] = app_without_backends.openapi()
    described: set[str] = {tag["name"] for tag in schema["tags"]}
    groups_by_path: dict[str, list[str]] = {
        path: operation.get("tags", [])
        for path, item in schema["paths"].items()
        for operation in item.values()
    }

    assert {
        path: groups
        for path, groups in groups_by_path.items()
        if len(groups) != 1 or not described.issuperset(groups)
    } == {}


async def body_that_must_not_be_read() -> Message:
    raise AssertionError("the body was read before the authentication")


def status_without_credentials(*, app: FastAPI, method: str, path: str) -> int:
    sent: list[Message] = []

    async def keep(message: Message) -> None:
        sent.append(message)

    scope: Scope = {
        "type": "http",
        "method": method.upper(),
        "path": path,
        "query_string": b"",
        "headers": [],
    }
    asyncio.run(app(scope, body_that_must_not_be_read, keep))
    return sent[0]["status"]


def test_every_versioned_route_refuses_a_call_without_credentials_before_reading_its_body(
    app_without_backends: FastAPI,
) -> None:
    status_by_route: dict[str, int] = {
        f"{method} {path}": status_without_credentials(app=app_without_backends, method=method, path=path)
        for path, operations in app_without_backends.openapi()["paths"].items()
        if path != LIVENESS_PATH
        for method in operations
    }

    assert set(status_by_route.values()) == {HTTPStatus.UNAUTHORIZED}, status_by_route


@pytest.mark.parametrize(
    argnames=("path", "status"),
    argvalues=[
        (LIVENESS_PATH, HTTPStatus.OK),
        (OPENAPI_PATH, HTTPStatus.OK),
        (DOCS_PATH, HTTPStatus.OK),
        (f"{DOCS_PATH}/oauth2-redirect", HTTPStatus.UNAUTHORIZED),
        ("/redoc", HTTPStatus.UNAUTHORIZED),
        ("/unknown", HTTPStatus.UNAUTHORIZED),
    ],
)
def test_only_the_listed_paths_are_open(app_without_backends: FastAPI, path: str, status: HTTPStatus) -> None:
    assert status_without_credentials(app=app_without_backends, method="GET", path=path) == status
