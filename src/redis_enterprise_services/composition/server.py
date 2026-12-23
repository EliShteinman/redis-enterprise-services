import uvicorn

from redis_enterprise_services.composition.app import create_app
from redis_enterprise_services.config.service.server_settings import ServerSettings


def serve() -> None:
    server: ServerSettings = ServerSettings.load()
    uvicorn.run(app=create_app(), host=server.host, port=server.port, log_config=None, ws="none")
