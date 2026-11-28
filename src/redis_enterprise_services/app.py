import asyncio
import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from starlette.exceptions import HTTPException
from starlette.types import ExceptionHandler

from redis_enterprise_services.api.middleware.unexpected_error_middleware import UnexpectedErrorMiddleware
from redis_enterprise_services.api.openapi_from_config import openapi_from_config
from redis_enterprise_services.api.rejections.error_handlers import (
    http_error_handler,
    service_error_handler,
    validation_error_handler,
)
from redis_enterprise_services.api.routes import (
    crdb_creation_route,
    crdb_deletion_route,
    creation_route,
    deletion_route,
    operation_route,
)
from redis_enterprise_services.api.routes.liveness_route import liveness_router
from redis_enterprise_services.composition.service_wiring import ServiceWiring
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.logger.configuration import configure_logging
from redis_enterprise_services.logger.quiet import QuietPathsMiddleware
from redis_enterprise_services.telemetry.installed_telemetry import installed_telemetry


def create_app(*, config: ServiceConfig) -> FastAPI:
    configure_logging(settings=config.log)
    app: FastAPI = FastAPI(title=config.telemetry.service_name, lifespan=lifespan)
    app.state.wiring = ServiceWiring(config=config)
    app.openapi = openapi_from_config(app=app, config=config)
    app.add_middleware(middleware_class=UnexpectedErrorMiddleware, errors=config.errors)
    app.add_exception_handler(
        exc_class_or_status_code=RedisEnterpriseServicesError,
        handler=cast(ExceptionHandler, service_error_handler(errors=config.errors)),
    )
    app.add_exception_handler(
        exc_class_or_status_code=RequestValidationError,
        handler=cast(ExceptionHandler, validation_error_handler(errors=config.errors)),
    )
    app.add_exception_handler(
        exc_class_or_status_code=HTTPException,
        handler=cast(ExceptionHandler, http_error_handler(errors=config.errors)),
    )
    quiet_paths: frozenset[str] = frozenset({config.api.liveness_path})
    app.include_router(router=liveness_router(path=config.api.liveness_path))
    app.include_router(router=creation_route.router)
    app.include_router(router=crdb_creation_route.router)
    app.include_router(router=deletion_route.router)
    app.include_router(router=crdb_deletion_route.router)
    app.include_router(router=operation_route.router)
    FastAPIInstrumentor.instrument_app(app=app, excluded_urls=excluded_urls(paths=quiet_paths))
    app.add_middleware(middleware_class=QuietPathsMiddleware, paths=quiet_paths)
    return app


def excluded_urls(*, paths: frozenset[str]) -> str:
    return ",".join(f"^[a-z]+://[^/]+{re.escape(path)}$" for path in sorted(paths))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    wiring: ServiceWiring = app.state.wiring
    with installed_telemetry(settings=wiring.config.telemetry):
        wiring.start()
        try:
            yield
        finally:
            await asyncio.to_thread(wiring.stop)
