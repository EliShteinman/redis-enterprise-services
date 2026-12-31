from fastapi import APIRouter

from redis_enterprise_services.api.routes.commands.creation_routes import CREATION_ROUTERS
from redis_enterprise_services.api.routes.commands.deletion_routes import DELETION_ROUTERS
from redis_enterprise_services.api.routes.commands.password_routes import PASSWORD_ROUTERS
from redis_enterprise_services.api.routes.commands.permissions_routes import PERMISSIONS_ROUTERS
from redis_enterprise_services.api.routes.commands.settings_routes import SETTINGS_ROUTERS
from redis_enterprise_services.api.routes.commands.site_routes import SITE_ROUTERS
from redis_enterprise_services.api.routes.commands.upgrade_routes import UPGRADE_ROUTERS

COMMAND_ROUTERS: list[APIRouter] = [
    *CREATION_ROUTERS,
    *DELETION_ROUTERS,
    *PERMISSIONS_ROUTERS,
    *SITE_ROUTERS,
    *SETTINGS_ROUTERS,
    *UPGRADE_ROUTERS,
    *PASSWORD_ROUTERS,
]
