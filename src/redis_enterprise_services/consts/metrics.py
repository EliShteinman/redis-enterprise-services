METER_NAME: str = "redis_enterprise_services"

SECONDS: str = "s"

OPERATION_SECONDS_BUCKETS: tuple[float, ...] = (1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200, 1800, 3600)
WAIT_SECONDS_BUCKETS: tuple[float, ...] = (0.1, 0.5, 1, 2, 5, 10, 20, 30, 60, 300)
CLUSTER_REQUEST_SECONDS_BUCKETS: tuple[float, ...] = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 35)

ANSWERED_RESULT: str = "answered"
UNKNOWN_ROUTE: str = "unknown"
