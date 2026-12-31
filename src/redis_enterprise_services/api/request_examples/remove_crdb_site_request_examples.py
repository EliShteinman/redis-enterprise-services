from fastapi.openapi.models import Example

REMOVE_CRDB_SITE_REQUEST_EXAMPLES: dict[str, Example] = {
    "remove_the_second_site": {
        "summary": "Remove cluster-b from a CRDB on cluster-a and cluster-b",
        "description": "crdb comes from the last result. cluster is the FQDN of the site to remove. The "
        "first remaining site sends the removal, and the leaving site's users, roles and ACLs are deleted "
        "after it.",
        "value": {
            "crdb": {
                "crdb_guid": "d71cefce-4e31-41fd-b654-37cbb2f39a01",
                "name": "orders",
                "sites": [
                    {"cluster": "cluster-a.net-a", "instance_id": 1, "db_uid": 3, "permissions": []},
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
            "cluster": "cluster-b.net-a",
        },
    },
}
