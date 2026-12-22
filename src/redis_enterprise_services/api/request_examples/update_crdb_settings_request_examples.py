from fastapi.openapi.models import Example

UPDATE_CRDB_SETTINGS_REQUEST_EXAMPLES: dict[str, Example] = {
    "memory_compression_and_shards": {
        "summary": "More memory, stronger compression and more shards on every site",
        "description": "crdb comes from the last result: crdb_guid and name, and per site its cluster, "
        "instance_id, db_uid and permissions. changes holds only the fields the user changed, each with one "
        "value for every site: the memory and the compression change first, and the shards count, which "
        "cannot be undone, changes last. The first site sends the CRDB commands.",
        "value": {
            "crdb": {
                "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
                "name": "orders",
                "sites": [
                    {
                        "cluster": "cluster-a.net-a",
                        "instance_id": 1,
                        "db_uid": 3,
                        "permissions": [
                            {
                                "user_uid": 12,
                                "user_name": "app",
                                "role_uid": 4,
                                "role_name": "orders-app-role",
                                "acl_uid": 9,
                            }
                        ],
                    },
                    {
                        "cluster": "cluster-b.net-a",
                        "instance_id": 2,
                        "db_uid": 5,
                        "permissions": [
                            {
                                "user_uid": 8,
                                "user_name": "app",
                                "role_uid": 6,
                                "role_name": "orders-app-role",
                                "acl_uid": 7,
                            }
                        ],
                    },
                ],
            },
            "changes": {"memory_size": 2147483648, "compression": 6, "shards_count": 4},
        },
    },
}
