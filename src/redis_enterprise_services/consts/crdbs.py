CRDB_TASK_ITEM_PATH: str = "/v1/crdb_tasks/{uid}"
CRDB_TASK_COMPLETED_STATUS: str = "finished"
CRDB_TASK_FAILED_STATUSES: frozenset[str] = frozenset({"failed", "canceled"})
CRDB_COLLECTION_PATH: str = "/v1/crdbs"
CRDB_ITEM_PATH: str = "/v1/crdbs/{uid}"
EXISTING_CRDB_TASK_ERROR_CODE: str = "job_exists"
CRDB_GUID_FIELD: str = "crdb_guid"
UNDO_TASK_ID_NAMESPACE: str = "redis-enterprise-services/crdb-undo-task"
