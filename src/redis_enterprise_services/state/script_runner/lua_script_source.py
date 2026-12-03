from importlib.resources import files

SCRIPTS_PACKAGE: str = "redis_enterprise_services.state.scripts"
LUA_SUFFIX: str = ".lua"


def lua_script_source(*, script_name: str) -> str:
    return files(SCRIPTS_PACKAGE).joinpath(script_name + LUA_SUFFIX).read_text(encoding="utf-8")
