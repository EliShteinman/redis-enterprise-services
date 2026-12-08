CRDB_TASK_ITEM_PATH: str = "/v1/crdb_tasks/{uid}"
CRDB_TASK_COMPLETED_STATUS: str = "finished"
CRDB_TASK_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "canceled"})
CRDB_TASK_ERRORS_FIELD: str = "errors"
CRDB_TASK_ERROR_CLUSTER_FIELD: str = "cluster_name"
CRDB_TASK_ERROR_CODE_FIELD: str = "error_code"
