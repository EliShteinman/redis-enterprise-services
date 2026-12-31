from fastapi.openapi.models import Example

PURGE_CRDB_SITE_REQUEST_EXAMPLES: dict[str, Example] = {
    "purge_the_removed_site": {
        "summary": "Clean cluster-b after it was removed by force and is back",
        "description": "site is detached_site of the forced removal's result, as is. The local database on "
        "cluster-b is deleted with every write only it holds, and then its users, roles and ACLs.",
        "value": {
            "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
            "name": "orders",
            "site": {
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
        },
    },
}
