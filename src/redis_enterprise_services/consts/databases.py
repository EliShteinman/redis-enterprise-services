DATABASE_ACTIVE_STATUS: str = "active"
DATABASE_CREATION_FAILED_STATUS: str = "creation-failed"
DATABASE_DELETING_STATUS: str = "delete-pending"
DATABASE_BUSY_ERROR_CODE: str = "db_busy"
IRREVERSIBLE_DATABASE_FIELDS: frozenset[str] = frozenset({"shards_count"})
