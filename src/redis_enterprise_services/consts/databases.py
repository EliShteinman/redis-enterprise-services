DATABASE_ACTIVE_STATUS: str = "active"
DATABASE_CREATION_FAILED_STATUS: str = "creation-failed"
DATABASE_REQUIRED_FIELDS: tuple[str, ...] = ("uid", "status", "endpoints")
DATABASE_ENDPOINTS_FIELD: str = "endpoints"
DATABASE_ENDPOINT_FIELDS: tuple[str, ...] = ("dns_name", "port", "addr")
ORDER_INSENSITIVE_DATABASE_FIELDS: frozenset[str] = frozenset({"roles_permissions"})
DATABASE_FIELDS_DEFAULTING_TO_EMPTY_LIST: frozenset[str] = frozenset({"roles_permissions"})
