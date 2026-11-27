import uvicorn

from redis_enterprise_services.app import create_app
from redis_enterprise_services.config.service_config import ServiceConfig


def serve(*, config: ServiceConfig) -> None:
    uvicorn.run(
        app=create_app(config=config), host=config.server.host, port=config.server.port, log_config=None
    )
