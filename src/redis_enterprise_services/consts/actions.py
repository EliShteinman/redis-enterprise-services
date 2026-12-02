ACTION_ITEM_PATH: str = "/v1/actions/{uid}"
ACTION_COMPLETED_STATUS: str = "completed"
ACTION_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "cancelled", "aborted"})
