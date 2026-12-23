from fastapi.openapi.models import Example

UPGRADE_DATABASE_REQUEST_EXAMPLES: dict[str, Example] = {
    "upgrade": {
        "summary": "Upgrade to Redis 8.6",
        "description": "target and database come from the last result.",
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
            "version": "8.6",
        },
    },
}
