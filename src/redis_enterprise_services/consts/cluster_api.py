CLUSTER_API_SCHEME: str = "https"
STATUS_FIELD: str = "status"
ERROR_CODE_FIELD: str = "error_code"
FIELDS_QUERY_NAME: str = "fields"
FIELDS_QUERY_SEPARATOR: str = ","
TRANSIENT_ERROR_CODES: frozenset[str] = frozenset({"busy", "db_busy", "wrong_cluster_state_id"})
ACTION_UID_FIELD: str = "action_uid"
NAME_FIELD: str = "name"
