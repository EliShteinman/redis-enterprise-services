from pathlib import Path

from redis_enterprise_services.config.service_config import load_service_config
from redis_enterprise_services.server import serve

LOCAL_CONFIG_DIR: Path = Path("helm/files")

if __name__ == "__main__":
    serve(config=load_service_config(config_dir=LOCAL_CONFIG_DIR))
