from typing import Protocol

from redis_enterprise_services.enums.operation import FinalizeAbandonedResult
from redis_enterprise_services.recovery.abandoned_finalization import AbandonedFinalization


class AbandonedFinalizer(Protocol):
    def finalize_if_still_abandoned(
        self, *, finalization: AbandonedFinalization
    ) -> FinalizeAbandonedResult: ...
