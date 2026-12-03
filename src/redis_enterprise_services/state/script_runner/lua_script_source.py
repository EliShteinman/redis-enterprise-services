from importlib.resources import files
from importlib.resources.abc import Traversable

SCRIPTS_PACKAGE: str = "redis_enterprise_services.state.scripts"
LIBRARY_FOLDER: str = "library"
LUA_SUFFIX: str = ".lua"
CHUNK_SEPARATOR: str = "\n"


def lua_script_source(*, script_name: str, library_names: tuple[str, ...]) -> str:
    scripts_folder: Traversable = files(SCRIPTS_PACKAGE)
    library_sources: list[str] = [
        lua_file_text(folder=scripts_folder / LIBRARY_FOLDER, name=name) for name in library_names
    ]
    return CHUNK_SEPARATOR.join([*library_sources, lua_file_text(folder=scripts_folder, name=script_name)])


def lua_file_text(*, folder: Traversable, name: str) -> str:
    return (folder / (name + LUA_SUFFIX)).read_text(encoding="utf-8")
