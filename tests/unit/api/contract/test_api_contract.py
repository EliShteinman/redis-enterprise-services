from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import Mock

import pytest
import schemathesis
from fastapi import FastAPI
from redis import Redis
from schemathesis import Case
from schemathesis.checks import positive_data_acceptance
from schemathesis.pytest.lazy import LazySchema
from schemathesis.schemas import BaseSchema

from redis_enterprise_services.api.app_state_dependencies import operation_store_from_app_state
from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.composition import background_wiring, state_wiring
from redis_enterprise_services.composition.app import create_app
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.operation_store import OperationStore

OPENAPI_PATH: str = "/openapi.json"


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
def test_every_route_answers_as_its_contract_says(case: Case[Any]) -> None:
    case.call_and_validate(  # pyright: ignore[reportUnknownMemberType]
        excluded_checks=[positive_data_acceptance]
    )
