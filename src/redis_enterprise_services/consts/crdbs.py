CRDB_TASK_ITEM_PATH: str = "/v1/crdb_tasks/{uid}"
CRDB_TASK_COMPLETED_STATUS: str = "finished"
CRDB_TASK_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "canceled"})
