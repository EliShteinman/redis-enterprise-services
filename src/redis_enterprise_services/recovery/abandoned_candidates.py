from typing import Protocol


class AbandonedCandidates(Protocol):
    def trace_ids(self) -> list[str]: ...
