REQUEST_CONTENT_TYPE: str = "application/json"

NETWORK_HEADER: str = "x-network"
CLUSTER_METHOD_HEADER: str = "x-edge-method"
CLUSTER_URL_HEADER: str = "x-edge-url"
CLUSTER_AUTHORIZATION_HEADER: str = "x-target-authorization"
CONTENT_TYPE_HEADER: str = "x-target-content-type"
CLUSTER_STATE_ID_HEADER: str = "x-target-cluster-state-id"
CRDB_TASK_ID_HEADER: str = "x-target-x-task-id"
RESULT_TTL_HEADER: str = "x-target-x-result-ttl"

CLUSTER_CLIENT_ERROR_CODE_HEADER: str = "x-edge-error"
CLUSTER_STATUS_CODE_HEADER: str = "x-edge-target-status"
RETURNED_CLUSTER_STATE_ID_HEADER: str = "cluster-state-id"

INVALID_REQUEST_CODE: str = "invalid_request"
UNAUTHORIZED_CODE: str = "unauthorized"
CONNECTION_FAILED_CODE: str = "connection_failed"
RESPONSE_REJECTED_CODE: str = "response_rejected"
