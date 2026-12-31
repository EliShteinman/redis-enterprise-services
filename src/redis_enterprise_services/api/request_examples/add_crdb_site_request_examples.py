from fastapi.openapi.models import Example

ADD_CRDB_SITE_REQUEST_EXAMPLES: dict[str, Example] = {
    "add_a_third_site": {
        "summary": "Add cluster-c to a CRDB on cluster-a and cluster-b",
        "description": "crdb comes from the last result. cluster is the FQDN of the cluster to add, on the "
        "same network. users are the users the new site gets, each with a password. The first site sends the "
        "addition.",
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
                    {"cluster": "cluster-b.net-a", "instance_id": 2, "db_uid": 5, "permissions": []},
                ],
            },
            "cluster": "cluster-c.net-a",
            "users": [{"name": "app", "acl_rule": "+@all ~orders:*", "password": "N3w-Passw0rd"}],
        },
    },
}
