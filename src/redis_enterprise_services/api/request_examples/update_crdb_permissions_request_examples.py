from fastapi.openapi.models import Example

UPDATE_CRDB_PERMISSIONS_REQUEST_EXAMPLES: dict[str, Example] = {
    "two_sites_add_one_user": {
        "summary": "Keep app on both sites and add analyst on both",
        "description": "crdb comes from the last result: crdb_guid and name, and per site its cluster, "
        "instance_id, db_uid and permissions. users is the whole list for every site: app is kept with its "
        "rule and password, analyst is new on both sites and needs a password, the same on both. The first "
        "site sends the CRDB command.",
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
            "users": [
                {"name": "app", "acl_rule": "+@all ~orders:*"},
                {"name": "analyst", "acl_rule": "+@read ~orders:*", "password": "An4lyst-Passw0rd"},
            ],
        },
    },
}
