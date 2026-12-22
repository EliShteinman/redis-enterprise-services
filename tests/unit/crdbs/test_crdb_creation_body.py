from pydantic import SecretStr

from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.config.defaults.database_defaults_settings import CrdbCreationSettings
from redis_enterprise_services.crdbs.crdb_creation_body import crdb_creation_body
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
