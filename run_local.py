import os

from redis_enterprise_services.composition.server import serve
from redis_enterprise_services.config.config_files import CONFIG_DIR_VARIABLE

LOCAL_CONFIG_DIR: str = "helm/files"

if __name__ == "__main__":
    os.environ.setdefault(CONFIG_DIR_VARIABLE, LOCAL_CONFIG_DIR)
    serve()
