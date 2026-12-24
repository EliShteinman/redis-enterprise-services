import asyncio
import re
import shutil
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from copy import deepcopy
from http import HTTPStatus
from pathlib import Path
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
from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE
from redis_enterprise_services.consts.api_paths import (
    CRDB_CREATION_PATH,
    CRDB_PERMISSIONS_UPDATE_PATH,
    CRDB_SETTINGS_UPDATE_PATH,
    CRDB_SITE_ADDITION_PATH,
    DATABASE_CREATION_PATH,
    DATABASE_DELETION_PATH,
    DATABASE_PERMISSIONS_UPDATE_PATH,
    DATABASE_SETTINGS_UPDATE_PATH,
    DOCS_PATH,
    OPENAPI_PATH,
    OPERATION_PATH,
)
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
def public_url() -> str | None:
    return None


@pytest.fixture
def app_without_backends(
    monkeypatch: pytest.MonkeyPatch, empty_state_redis: Mock, public_url: str | None
) -> FastAPI:
    if public_url:
        monkeypatch.setenv(name="RES_API__PUBLIC_URL", value=public_url)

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


EXAMPLE_CLUSTERS: str = """
clusters:
  prod:
    username: admin
    password: unused
    default_user_password: unused
    api_port: 9443
    networks:
      net-a:
        sites:
          NY:
            clusters:
              cluster-a.net-a: {type: generic}
              cluster-b.net-a: {type: generic}
              cluster-c.net-a: {type: generic}
"""


@pytest.fixture
def example_clusters(monkeypatch: pytest.MonkeyPatch, config_dir: Path, tmp_path: Path) -> None:
    directory: Path = tmp_path / "config"
    shutil.copytree(src=config_dir, dst=directory)
    (directory / "clusters.yaml").write_text(data=EXAMPLE_CLUSTERS)
    monkeypatch.setenv(name=CONFIG_DIR_VARIABLE, value=str(directory))


OPERATION_LOCATION: str = "/v1/operations/4bf92f3577b34da6a3ce929d0e0e4736"


@pytest.mark.usefixtures("example_clusters")
@pytest.mark.parametrize(
    argnames=("public_url", "location"),
    argvalues=[
        (None, OPERATION_LOCATION),
        ("https://gateway.example/redis", f"https://gateway.example/redis{OPERATION_LOCATION}"),
    ],
)
def test_an_accepted_command_points_to_its_operation(
    api_schema: BaseSchema,
    caller_credentials: dict[str, str],
    location: str,
) -> None:
    content: dict[str, Any] = api_schema.raw_schema["paths"][DATABASE_DELETION_PATH]["post"]["requestBody"]
    example: dict[str, Any] = next(iter(content["content"]["application/json"]["examples"].values()))

    response: Response = post_case(
        api_schema=api_schema,
        path=DATABASE_DELETION_PATH,
        headers=caller_credentials | TRACEPARENT,
        body=example["value"],
    )

    assert (response.status_code, response.headers.get("location")) == (HTTPStatus.ACCEPTED, [location]), (
        response.json()
    )


TOO_LONG_ACL_RULE: str = "+get " * 100
CREATION_SPEC: tuple[str, ...] = ("spec", "database")


@pytest.mark.usefixtures("example_clusters")
@pytest.mark.parametrize(
    argnames=("path", "place", "value", "message"),
    argvalues=[
        (DATABASE_CREATION_PATH, (*CREATION_SPEC, "shards_count"), 51, "shards_count"),
        (DATABASE_CREATION_PATH, ("spec", "users", 0, "acl_rule"), TOO_LONG_ACL_RULE, "acl_rule"),
        (CRDB_CREATION_PATH, (*CREATION_SPEC, "memory_size"), 10**15, "memory_size"),
        (CRDB_CREATION_PATH, ("spec", "users", 0, "acl_rule"), "+get|x", "acl_rule"),
        (DATABASE_SETTINGS_UPDATE_PATH, ("changes", "shards_count"), 51, "shards_count"),
        (CRDB_SETTINGS_UPDATE_PATH, ("changes", "memory_size"), 10**15, "memory_size"),
        (DATABASE_PERMISSIONS_UPDATE_PATH, ("users", 0, "acl_rule"), TOO_LONG_ACL_RULE, "acl_rule"),
        (CRDB_PERMISSIONS_UPDATE_PATH, ("users", 0, "acl_rule"), "+get|x", "acl_rule"),
        (CRDB_SITE_ADDITION_PATH, ("users", 0, "acl_rule"), TOO_LONG_ACL_RULE, "acl_rule"),
    ],
)
def test_a_command_above_a_request_limit_is_refused(
    api_schema: BaseSchema,
    caller_credentials: dict[str, str],
    path: str,
    place: tuple[str | int, ...],
    value: str | int,
    message: str,
) -> None:
    body: dict[str, Any] = example_with(api_schema=api_schema, path=path, place=place, value=value)
    response: Response = post_case(
        api_schema=api_schema, path=path, headers=caller_credentials | TRACEPARENT, body=body
    )

    assert (response.status_code, message in response.json()["error"]["message"]) == (
        HTTPStatus.UNPROCESSABLE_ENTITY,
        True,
    ), response.json()


def post_case(
    *, api_schema: BaseSchema, path: str, headers: dict[str, str], body: dict[str, Any]
) -> Response:
    operation: Any = api_schema[path]["POST"]  # pyright: ignore[reportUnknownVariableType]
    return operation.Case(headers=headers, media_type="application/json", body=body).call()


def example_with(
    *, api_schema: BaseSchema, path: str, place: tuple[str | int, ...], value: str | int
) -> dict[str, Any]:
    content: dict[str, Any] = api_schema.raw_schema["paths"][path]["post"]["requestBody"]["content"]
    examples: dict[str, Any] = content["application/json"]["examples"]
    body: dict[str, Any] = deepcopy(next(iter(examples.values()))["value"])
    parent: Any = body
    for step in place[:-1]:
        parent = parent[step]
    parent[place[-1]] = value
    return body


def test_the_contract_shows_the_request_limits(app_without_backends: FastAPI) -> None:
    models: dict[str, Any] = app_without_backends.openapi()["components"]["schemas"]
    acl_rule: dict[str, Any] = models["DatabaseUserSpec"]["properties"]["acl_rule"]

    assert (
        maximum_of(field=models["NewDatabase"]["properties"]["shards_count"]),
        maximum_of(field=models["DatabaseChanges"]["properties"]["memory_size"]),
        acl_rule["maxLength"],
        [bool(re.search(rule["pattern"], "+get|x")) for rule in acl_rule["allOf"]],
        models["UpdateDatabasePasswordRequest"]["properties"]["password"]["maxLength"],
        models["UpdateCrdbPasswordRequest"]["properties"]["password"]["maxLength"],
    ) == (50, 805306368000, 256, [False], 50, 50)


def maximum_of(*, field: dict[str, Any]) -> int:
    return next(option["maximum"] for option in [field, *field.get("anyOf", [])] if "maximum" in option)
