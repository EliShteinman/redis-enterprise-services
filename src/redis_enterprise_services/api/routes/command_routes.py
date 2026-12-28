from fastapi import APIRouter

from redis_enterprise_services.api.routes.commands.creation_routes import CREATION_ROUTERS
from redis_enterprise_services.api.routes.commands.deletion_routes import DELETION_ROUTERS
from redis_enterprise_services.api.routes.commands.permissions_routes import PERMISSIONS_ROUTERS

COMMAND_ROUTERS: list[APIRouter] = [
    *CREATION_ROUTERS,
    *DELETION_ROUTERS,
    *PERMISSIONS_ROUTERS,
]
