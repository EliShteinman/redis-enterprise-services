from typing import ClassVar

from redis_enterprise_services.state.script_calls.owned_locks_call import OwnedLocksCall


class AcquireAllOrReturnHolderCall(OwnedLocksCall):
    script_name: ClassVar[str] = "acquire_all_or_return_holder"
