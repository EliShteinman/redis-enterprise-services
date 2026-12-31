from pydantic import SecretStr

from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.crdbs.crdb_request_bodies import (
    crdb_creation_body,
    forced_instance_removal_body,
    instance_addition_body,
    instance_removal_body,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import CrdbCreationBody
from redis_enterprise_services.dtos.cluster.database_creation_body import DatabaseCreationBody
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials

CREDENTIALS: ClusterCredentials = ClusterCredentials(username="admin", password=SecretStr("secret"))
SETTINGS: CrdbCreationSettings = CrdbCreationSettings(
    causal_consistency=False, encryption=False, compression=3
)
DATABASE: DatabaseCreationBody = DatabaseCreationBody(
    name="orders", memory_size=100, tags=[], default_user_password="p"
)
MEMBERS: list[ClusterTarget] = [
    ClusterTarget(
        address=ClusterAddress(network="net-a", api_url="https://cluster-a.net-a:9443"),
        credentials=CREDENTIALS,
    ),
    ClusterTarget(
        address=ClusterAddress(network="net-a", api_url="https://cluster-b.net-a:9443"),
        credentials=CREDENTIALS,
    ),
]


def test_each_member_is_an_instance_named_by_the_host_of_its_api_url() -> None:
    body: CrdbCreationBody = crdb_creation_body(
        name="orders", default_db_config=DATABASE, members=MEMBERS, settings=SETTINGS
    )

    assert [instance.cluster.name for instance in body.instances] == ["cluster-a.net-a", "cluster-b.net-a"]


def test_every_instance_carries_the_configured_compression_explicitly() -> None:
    body: CrdbCreationBody = crdb_creation_body(
        name="orders", default_db_config=DATABASE, members=MEMBERS, settings=SETTINGS
    )

    assert [instance.compression for instance in body.instances] == [3, 3]


def test_every_instance_sends_the_cluster_admin_password_as_plain_text() -> None:
    body: CrdbCreationBody = crdb_creation_body(
        name="orders", default_db_config=DATABASE, members=MEMBERS, settings=SETTINGS
    )

    sent: list[str] = [
        instance["cluster"]["credentials"]["password"]
        for instance in body.model_dump(mode="json")["instances"]
    ]
    assert sent == ["secret", "secret"]


def test_an_added_instance_is_the_cluster_with_its_credentials_and_compression() -> None:
    assert instance_addition_body(member=MEMBERS[1], compression=3).model_dump(mode="json") == {
        "add_instances": [
            {
                "cluster": {
                    "url": "https://cluster-b.net-a:9443",
                    "name": "cluster-b.net-a",
                    "credentials": {"username": "admin", "password": "secret"},
                },
                "compression": 3,
            }
        ]
    }


def test_a_removed_instance_is_named_by_id_inside_an_object_as_the_cluster_requires() -> None:
    assert instance_removal_body(instance_id=2).model_dump(mode="json", exclude_none=True) == {
        "remove_instances": {"instances": [2]}
    }


def test_a_forced_removal_says_so_inside_the_same_object() -> None:
    assert forced_instance_removal_body(instance_id=2).model_dump(mode="json") == {
        "remove_instances": {"instances": [2], "force_remove": True}
    }
