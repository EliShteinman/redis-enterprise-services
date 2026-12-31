from fastapi.openapi.models import Example

DELETE_DATABASE_REQUEST_EXAMPLES: dict[str, Example] = {
    "two_users": {
        "summary": "A database with two users, as its creation result reported them",
        "description": "Every value comes from the creation result: cluster, db_uid and name from the "
        "database, and one permissions item per user.",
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
                    {
                        "user_uid": 13,
                        "user_name": "reporter",
                        "role_uid": 5,
                        "role_name": "orders-reporter-role",
                        "acl_uid": 10,
                    },
                ],
            },
        },
    },
}
