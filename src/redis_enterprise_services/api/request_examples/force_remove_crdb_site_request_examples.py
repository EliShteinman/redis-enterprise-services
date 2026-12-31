from fastapi.openapi.models import Example

FORCE_REMOVE_CRDB_SITE_REQUEST_EXAMPLES: dict[str, Example] = {
    "remove_the_silent_second_site": {
        "summary": "Remove cluster-b, which does not answer, from a CRDB on cluster-a and cluster-b",
        "description": "crdb comes from the last result, with the site that does not answer. cluster is the "
        "FQDN of that site. The first other site sends the removal. The result's detached_site names what "
        "stayed on cluster-b.",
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
