from typing import ClassVar

from redis_enterprise_services.state.script_calls.owned_locks_call import OwnedLocksCall


class ReleaseOwnedCall(OwnedLocksCall):
    script_name: ClassVar[str] = "release_owned"
    lua_library_names: ClassVar[tuple[str, ...]] = ("release_owned_locks",)
