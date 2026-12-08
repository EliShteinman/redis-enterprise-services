import asyncio
import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI, params
from fastapi.exceptions import RequestValidationError
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from starlette.exceptions import HTTPException
from starlette.types import ExceptionHandler

from redis_enterprise_services.api.authentication.authentication_dependency import authentication_dependency
from redis_enterprise_services.api.authentication.basic_credentials_authenticator import (
    BasicCredentialsAuthenticator,
)
from redis_enterprise_services.api.middleware.unexpected_error_middleware import UnexpectedErrorMiddleware
from redis_enterprise_services.api.openapi_contract_details import openapi_with_contract_details
from redis_enterprise_services.api.rejections.error_handlers import (
    handle_http_error,
    handle_service_error,
    handle_unauthenticated,
    handle_validation_error,
)
from redis_enterprise_services.api.routes import (
    crdb_creation_route,
    crdb_deletion_route,
    crdb_permissions_update_route,
    creation_route,
    deletion_route,
    operation_route,
    permissions_update_route,
)
from redis_enterprise_services.api.routes.liveness_route import liveness_router
from redis_enterprise_services.composition.service_wiring import ServiceWiring
from redis_enterprise_services.config.service.api_settings import ApiSettings
from redis_enterprise_services.config.service.auth_settings import AuthSettings
from redis_enterprise_services.config.service.log_settings import LogSettings
from redis_enterprise_services.config.service.telemetry_settings import TelemetrySettings
from redis_enterprise_services.exceptions.authentication import UnauthenticatedError
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.logger.configuration import configure_logging
from redis_enterprise_services.logger.quiet import QuietPathsMiddleware
from redis_enterprise_services.telemetry.installed_telemetry import installed_telemetry


def create_app() -> FastAPI:
    configure_logging(settings=LogSettings.load())
    telemetry: TelemetrySettings = TelemetrySettings.load()
    api: ApiSettings = ApiSettings.load()
    app: FastAPI = FastAPI(title=telemetry.service_name, lifespan=lifespan)
    app.state.telemetry = telemetry
    app.state.wiring = ServiceWiring()
    app.openapi = openapi_with_contract_details(app=app)
    add_error_handlers(app=app)
    include_routes(app=app, liveness_path=api.liveness_path, authentication=request_authentication())
    add_middlewares(app=app, quiet_paths=frozenset({api.liveness_path}))
    reject_contract_mismatch(app=app)
    return app


def add_middlewares(*, app: FastAPI, quiet_paths: frozenset[str]) -> None:
    app.add_middleware(middleware_class=UnexpectedErrorMiddleware)
    FastAPIInstrumentor.instrument_app(app=app, excluded_urls=excluded_urls(paths=quiet_paths))
    app.add_middleware(middleware_class=QuietPathsMiddleware, paths=quiet_paths)


def reject_contract_mismatch(*, app: FastAPI) -> None:
    app.openapi()


def add_error_handlers(*, app: FastAPI) -> None:
    app.add_exception_handler(
        exc_class_or_status_code=RedisEnterpriseServicesError,
        handler=cast(ExceptionHandler, handle_service_error),
    )
    app.add_exception_handler(
        exc_class_or_status_code=UnauthenticatedError,
        handler=cast(ExceptionHandler, handle_unauthenticated),
    )
    app.add_exception_handler(
        exc_class_or_status_code=RequestValidationError,
        handler=cast(ExceptionHandler, handle_validation_error),
    )
    app.add_exception_handler(
        exc_class_or_status_code=HTTPException,
        handler=cast(ExceptionHandler, handle_http_error),
    )


def request_authentication() -> params.Depends:
    settings: AuthSettings = AuthSettings.load()
    return authentication_dependency(
        authenticator=BasicCredentialsAuthenticator(username=settings.username, password=settings.password)
    )


def include_routes(*, app: FastAPI, liveness_path: str, authentication: params.Depends) -> None:
    app.include_router(router=liveness_router(path=liveness_path))
    app.include_router(router=creation_route.router, dependencies=[authentication])
    app.include_router(router=crdb_creation_route.router, dependencies=[authentication])
    app.include_router(router=deletion_route.router, dependencies=[authentication])
    app.include_router(router=crdb_deletion_route.router, dependencies=[authentication])
    app.include_router(router=permissions_update_route.router, dependencies=[authentication])
    app.include_router(router=crdb_permissions_update_route.router, dependencies=[authentication])
    app.include_router(router=operation_route.router, dependencies=[authentication])


def excluded_urls(*, paths: frozenset[str]) -> str:
    return ",".join(f"^[a-z]+://[^/]+{re.escape(path)}$" for path in sorted(paths))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    wiring: ServiceWiring = app.state.wiring
    telemetry: TelemetrySettings = app.state.telemetry
    with installed_telemetry(settings=telemetry):
        wiring.start()
        try:
            yield
        finally:
            await asyncio.to_thread(wiring.stop)
