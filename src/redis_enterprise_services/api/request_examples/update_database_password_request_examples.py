from fastapi.openapi.models import Example

UPDATE_DATABASE_PASSWORD_REQUEST_EXAMPLES: dict[str, Example] = {
    "new_password": {
        "summary": "Change the default user's password",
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
            "password": "N3w-Default-Passw0rd",
        },
    },
}
