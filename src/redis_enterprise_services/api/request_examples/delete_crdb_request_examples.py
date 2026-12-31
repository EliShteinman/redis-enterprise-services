from fastapi.openapi.models import Example

DELETE_CRDB_REQUEST_EXAMPLES: dict[str, Example] = {
    "two_sites": {
        "summary": "An Active-Active database on two sites with one user, as its creation result reported it",
        "description": "Every value comes from the creation result: crdb_guid and name from the database, "
        "and per site its cluster, instance_id, db_uid and permissions. The first site sends the CRDB "
        "delete.",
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
                                "role_uid": 3,
                                "role_name": "orders-app-role",
                                "acl_uid": 6,
                            }
                        ],
                    },
                ],
            },
        },
    },
}
