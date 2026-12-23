CLUSTER_API_SCHEME: str = "https"
FIELDS_QUERY_NAME: str = "fields"
FIELDS_QUERY_SEPARATOR: str = ","
TRANSIENT_ERROR_CODES: frozenset[str] = frozenset({"busy", "db_busy", "wrong_cluster_state_id"})
NODES_PATH: str = "/v1/nodes"
