from fastapi.openapi.models import Example

UPDATE_DATABASE_SETTINGS_REQUEST_EXAMPLES: dict[str, Example] = {
    "memory_eviction_and_shards": {
        "summary": "More memory, another eviction policy and more shards",
        "description": "target and database come from the last result. changes holds only the fields the "
        "user changed: the memory and the eviction policy change first, and the shards count, which "
        "cannot be undone, changes last.",
        "value": {
            "target": {"cluster": "cluster-a.net-a"},
            "database": {
                "db_uid": 7,
                "name": "orders",
                "permissions": [
                    {
                        "user_uid": 12,
                        "user_name": "app",
                        "role_uid": 4,
                        "role_name": "orders-app-role",
                        "acl_uid": 9,
                    },
                ],
            },
            "changes": {"memory_size": 2147483648, "eviction_policy": "allkeys-lru", "shards_count": 4},
        },
    },
    "persistence": {
        "summary": "Snapshots instead of an append-only file",
        "description": "data_persistence changes without snapshot_policy, so the configured snapshot_policy "
        "is set with it.",
        "value": {
            "target": {"cluster": "cluster-a.net-a"},
            "database": {"db_uid": 7, "name": "orders", "permissions": []},
            "changes": {"data_persistence": "snapshot"},
        },
    },
}
