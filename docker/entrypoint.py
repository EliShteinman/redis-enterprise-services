from redis_enterprise_services.config.config_files import config_dir_from_environment
from redis_enterprise_services.config.service_config import load_service_config
from redis_enterprise_services.server import serve

if __name__ == "__main__":
    serve(config=load_service_config(config_dir=config_dir_from_environment()))
