from fastapi.openapi.models import Example

UPDATE_DATABASE_PERMISSIONS_REQUEST_EXAMPLES: dict[str, Example] = {
    "add_change_remove": {
        "summary": "Keep app with a new rule and password, remove reporter, add analyst",
        "description": "target and database come from the last result. users is the whole list the database "
        "should have: app is kept (its ACL gets the new rule, and the new password is set), reporter is not "
        "in it and is removed, analyst is new and is added with its password.",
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
            "users": [
                {"name": "app", "acl_rule": "+@all -@dangerous ~orders:*", "password": "N3w-Passw0rd"},
                {"name": "analyst", "acl_rule": "+@read ~orders:*", "password": "An4lyst-Passw0rd"},
            ],
        },
    },
}
