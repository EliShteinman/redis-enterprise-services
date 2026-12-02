from pydantic import JsonValue

from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.models.database_tag import DatabaseTag

BUILDER: DatabaseCreationBodyBuilder = DatabaseCreationBodyBuilder(
    default_tags=[DatabaseTag(key="team", value="core")]
)
DATABASE: DatabaseToCreate = DatabaseToCreate(
    name="orders", memory_size=104857600, data_persistence="aof", default_user_password="c1-s3cret"
)


def test_the_creation_body_has_the_default_user_secret_the_default_tags_and_only_set_fields() -> None:
    body: dict[str, JsonValue] = BUILDER(spec=DATABASE)

    assert body == {
        "name": "orders",
        "memory_size": 104857600,
        "data_persistence": "aof",
        "default_user": True,
        "tags": [{"key": "team", "value": "core"}],
        "authentication_redis_pass": "c1-s3cret",
    }


def test_the_default_user_password_stays_out_of_the_stored_step_input() -> None:
    assert "default_user_password" not in DATABASE.model_dump(mode="json")
