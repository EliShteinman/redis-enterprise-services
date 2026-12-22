CRDB_TASK_ITEM_PATH: str = "/v1/crdb_tasks/{uid}"
CRDB_TASK_COMPLETED_STATUS: str = "finished"
CRDB_TASK_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "canceled"})
CRDB_COLLECTION_PATH: str = "/v1/crdbs"
CRDB_ITEM_PATH: str = "/v1/crdbs/{uid}"
CRDB_LIST_FIELD: str = "crdbs"
CRDB_TASK_ID_FIELD: str = "id"
