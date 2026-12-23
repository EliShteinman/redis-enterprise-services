import pytest
from pydantic import JsonValue, SecretStr

from redis_enterprise_services.config.defaults.database_defaults_settings import (
    CrdbCreationSettings,
    DatabaseDefaultsSettings,
)
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues, SnapshotRule
from redis_enterprise_services.planning.spec.database_changes import DatabaseChanges
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_defaults_validation import (
    reject_configured_shards_above_limit,
    reject_invalid_defaults_on_any_cluster,
)
from redis_enterprise_services.planning.spec.database_spec import CrdbSpec

ADMIN: ClusterCredentials = ClusterCredentials(username="admin", password=SecretStr("secret"))
DEFAULT_USER_PASSWORD: SecretStr = SecretStr("default-user-secret")

PERSISTENCE_VALUES: dict[str, dict[str, JsonValue]] = {
    "aof": {"aof_policy": "appendfsync-every-sec"},
    "snapshot": {"snapshot_policy": [{"secs": 3600, "writes": 1}]},
}
SHARDING_VALUES: dict[str, JsonValue] = {
    "shard_key_regex": [{"regex": ".*\\{(?<tag>.*)\\}.*"}],
    "shards_count": 2,
}
NO_PERSISTENCE_VALUES: dict[str, dict[str, JsonValue]] = {"aof": {}, "snapshot": {}}
CRDB: CrdbCreationSettings = CrdbCreationSettings(causal_consistency=False, encryption=False, compression=3)
REQUESTED: NewDatabase = NewDatabase(name="orders", memory_size=104857600)


def defaults_settings(
    *,
    database: dict[str, JsonValue],
    persistence_values: dict[str, dict[str, JsonValue]] | None = None,
    active_active_database: dict[str, JsonValue] | None = None,
    sharding_values: dict[str, JsonValue] | None = None,
) -> DatabaseDefaultsSettings:
    return DatabaseDefaultsSettings.model_validate(
        {
            "single_site": {
                "database": database,
                "persistence_values": PERSISTENCE_VALUES
                if persistence_values is None
                else persistence_values,
                "sharding_values": SHARDING_VALUES if sharding_values is None else sharding_values,
            },
            "active_active": {
                "database": active_active_database or {},
                "persistence_values": PERSISTENCE_VALUES,
                "sharding_values": SHARDING_VALUES,
                "crdb": CRDB,
            },
        }
    )


DEFAULTS: DatabaseDefaults = DatabaseDefaults(
    settings=defaults_settings(database={"replication": True, "data_persistence": "aof"})
)


def cluster(
    *,
    database: dict[str, JsonValue] | None = None,
    active_active_database: dict[str, JsonValue] | None = None,
    crdb: dict[str, JsonValue] | None = None,
) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn="c1",
        network="net-a",
        environment=Environment.PROD,
        site="ny",
        type=ClusterType.GENERIC,
        api_url="https://c1:9443",
        database_override_levels=[DatabaseValues.model_validate(database)] if database else [],
        active_active_database_override_levels=(
            [DatabaseValues.model_validate(active_active_database)] if active_active_database else []
        ),
        crdb_overrides=CrdbValues.model_validate(crdb or {}),
        credentials=ADMIN,
        default_user_password=DEFAULT_USER_PASSWORD,
    )


def test_the_defaults_fill_what_the_request_left_out() -> None:
    database: NewDatabase = DEFAULTS.fill_in(
        cluster=cluster(), requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE
    )

    assert (database.replication, database.data_persistence) == (True, "aof")


def test_a_value_set_on_the_cluster_beats_the_default() -> None:
    filled: NewDatabase = DEFAULTS.fill_in(
        cluster=cluster(database={"replication": False}), requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE
    )

    assert filled.replication is False


def test_the_request_beats_every_default() -> None:
    requested: NewDatabase = NewDatabase(name="orders", memory_size=104857600, replication=True)

    assert (
        DEFAULTS.fill_in(
            cluster=cluster(database={"replication": False}),
            requested=requested,
            kind=DatabaseKind.SINGLE_SITE,
        ).replication
        is True
    )


def test_a_field_sent_as_null_keeps_the_default() -> None:
    requested: NewDatabase = NewDatabase(name="orders", memory_size=104857600, replication=None)

    assert (
        DEFAULTS.fill_in(cluster=cluster(), requested=requested, kind=DatabaseKind.SINGLE_SITE).replication
        is True
    )


@pytest.mark.parametrize(
    argnames=("kind", "eviction_policy"),
    argvalues=[(DatabaseKind.SINGLE_SITE, "volatile-lru"), (DatabaseKind.ACTIVE_ACTIVE, "noeviction")],
)
def test_the_active_active_defaults_apply_only_to_active_active(
    kind: DatabaseKind, eviction_policy: str
) -> None:
    defaults: DatabaseDefaults = DatabaseDefaults(
        settings=defaults_settings(
            database={"eviction_policy": "volatile-lru"},
            active_active_database={"eviction_policy": "noeviction"},
        )
    )

    filled: NewDatabase = defaults.fill_in(cluster=cluster(), requested=REQUESTED, kind=kind)

    assert filled.eviction_policy == eviction_policy


def test_a_single_site_default_never_reaches_an_active_active_database() -> None:
    defaults: DatabaseDefaults = DatabaseDefaults(settings=defaults_settings(database={"replication": False}))

    filled: NewDatabase = defaults.fill_in(
        cluster=cluster(), requested=REQUESTED, kind=DatabaseKind.ACTIVE_ACTIVE
    )

    assert filled.replication is None


def test_the_active_active_values_of_the_cluster_apply_to_active_active() -> None:
    filled: NewDatabase = DEFAULTS.fill_in(
        cluster=cluster(active_active_database={"replication": False}),
        requested=REQUESTED,
        kind=DatabaseKind.ACTIVE_ACTIVE,
    )

    assert filled.replication is False


@pytest.mark.parametrize(
    argnames=("data_persistence", "aof_policy", "snapshot_policy"),
    argvalues=[
        pytest.param(None, "appendfsync-every-sec", None, id="default-aof"),
        pytest.param("snapshot", None, [SnapshotRule(secs=3600, writes=1)], id="snapshot"),
        pytest.param("disabled", None, None, id="disabled"),
    ],
)
def test_only_the_settings_of_the_chosen_persistence_mode_are_filled_in(
    data_persistence: str | None, aof_policy: str | None, snapshot_policy: list[SnapshotRule] | None
) -> None:
    requested: NewDatabase = NewDatabase.model_validate(
        obj={"name": "orders", "memory_size": 104857600, "data_persistence": data_persistence}
    )

    filled: NewDatabase = DEFAULTS.fill_in(
        cluster=cluster(), requested=requested, kind=DatabaseKind.SINGLE_SITE
    )

    assert (filled.aof_policy, filled.snapshot_policy) == (aof_policy, snapshot_policy)


def test_a_requested_persistence_setting_beats_the_default_of_its_mode() -> None:
    requested: NewDatabase = NewDatabase.model_validate(
        obj={
            "name": "orders",
            "memory_size": 104857600,
            "data_persistence": "snapshot",
            "snapshot_policy": [{"secs": 60, "writes": 100}],
        }
    )

    filled: NewDatabase = DEFAULTS.fill_in(
        cluster=cluster(), requested=requested, kind=DatabaseKind.SINGLE_SITE
    )

    assert filled.snapshot_policy == [SnapshotRule(secs=60, writes=100)]


def defaults_checked_on(
    *, configured: ConfiguredCluster, database: dict[str, JsonValue] | None = None
) -> DatabaseDefaults:
    settings: DatabaseDefaultsSettings = defaults_settings(database=database or {"data_persistence": "aof"})
    reject_invalid_defaults_on_any_cluster(settings=settings, clusters=[configured])
    return DatabaseDefaults(settings=settings)


def test_a_cluster_may_set_the_policy_of_the_default_mode() -> None:
    configured: ConfiguredCluster = cluster(database={"aof_policy": "appendfsync-always"})

    filled: NewDatabase = defaults_checked_on(configured=configured).fill_in(
        cluster=configured, requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE
    )

    assert filled.aof_policy == "appendfsync-always"


@pytest.mark.parametrize(
    argnames="configured",
    argvalues=[
        pytest.param(
            cluster(database={"snapshot_policy": [{"secs": 60, "writes": 1}]}), id="other-mode-policy"
        ),
        pytest.param(
            cluster(database={"sharding": False, "shard_key_regex": [{"regex": "(?<tag>.*)"}]}),
            id="clashing-values",
        ),
        pytest.param(
            cluster(
                active_active_database={"data_persistence": "snapshot", "aof_policy": "appendfsync-always"}
            ),
            id="clash-only-on-active-active",
        ),
    ],
)
def test_values_on_a_cluster_that_cannot_apply_stop_at_startup(configured: ConfiguredCluster) -> None:
    with pytest.raises(expected_exception=ConfigurationError):
        defaults_checked_on(configured=configured)


def test_a_cluster_that_turns_persistence_off_drops_the_default_policy() -> None:
    configured: ConfiguredCluster = cluster(database={"data_persistence": "disabled"})
    defaults: DatabaseDefaults = defaults_checked_on(
        configured=configured, database={"data_persistence": "aof", "aof_policy": "appendfsync-always"}
    )

    filled: NewDatabase = defaults.fill_in(
        cluster=configured, requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE
    )

    assert (filled.data_persistence, filled.aof_policy) == ("disabled", None)


SHARDED: dict[str, JsonValue] = {
    "sharding": True,
    "shards_count": 2,
    "shard_key_regex": [{"regex": "(?<tag>.*)"}],
}


def filled(*, request: dict[str, JsonValue], database: dict[str, JsonValue] | None = None) -> NewDatabase:
    defaults: DatabaseDefaults = DatabaseDefaults(
        settings=defaults_settings(database=database or {}, persistence_values=NO_PERSISTENCE_VALUES)
    )
    requested: NewDatabase = NewDatabase.model_validate(
        obj={"name": "orders", "memory_size": 104857600, **request}
    )
    return defaults.fill_in(cluster=cluster(), requested=requested, kind=DatabaseKind.SINGLE_SITE)


def sharding_of(database: NewDatabase) -> tuple[object, ...]:
    regex: list[str] | None = (
        None if database.shard_key_regex is None else [r.regex for r in database.shard_key_regex]
    )
    return database.sharding, database.shards_count, regex


@pytest.mark.parametrize(
    argnames=("request_values", "expected"),
    argvalues=[
        pytest.param(
            {"shards_count": 4}, (True, 4, [".*\\{(?<tag>.*)\\}.*"]), id="several shards turn sharding on"
        ),
        pytest.param(
            {"sharding": True},
            (True, 2, [".*\\{(?<tag>.*)\\}.*"]),
            id="sharding gets the default rules and count",
        ),
        pytest.param(
            {"shard_key_regex": [{"regex": "(?<k>.*)"}]},
            (True, 2, ["(?<k>.*)"]),
            id="own rules turn sharding on",
        ),
        pytest.param({"sharding": False}, (False, 1, None), id="sharding off sends one shard"),
    ],
)
def test_a_request_completes_its_sharding_from_the_defaults(
    request_values: dict[str, JsonValue], expected: tuple[object, ...]
) -> None:
    assert sharding_of(filled(request=request_values)) == expected


def test_a_request_that_turns_sharding_off_drops_the_sharded_defaults() -> None:
    assert sharding_of(filled(request={"sharding": False}, database=SHARDED)) == (False, 1, None)


def test_a_request_that_leaves_sharding_out_keeps_the_sharded_defaults() -> None:
    assert sharding_of(filled(request={}, database=SHARDED)) == (True, 2, ["(?<tag>.*)"])


def test_a_cluster_that_turns_sharding_off_starts_and_drops_the_sharded_defaults() -> None:
    configured: ConfiguredCluster = cluster(database={"sharding": False})
    defaults: DatabaseDefaults = defaults_checked_on(configured=configured, database=SHARDED)

    assert sharding_of(
        defaults.fill_in(cluster=configured, requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE)
    ) == (
        False,
        1,
        None,
    )


UNSHARDED: dict[str, JsonValue] = {"sharding": False}


@pytest.mark.parametrize(
    argnames=("request_values", "expected"),
    argvalues=[
        pytest.param({"shards_count": 4}, (True, 4, [".*\\{(?<tag>.*)\\}.*"]), id="several shards"),
        pytest.param({"shard_key_regex": [{"regex": "(?<k>.*)"}]}, (True, 2, ["(?<k>.*)"]), id="own rules"),
    ],
)
def test_a_request_turns_sharding_on_over_defaults_that_turn_it_off(
    request_values: dict[str, JsonValue], expected: tuple[object, ...]
) -> None:
    assert sharding_of(filled(request=request_values, database=UNSHARDED)) == expected


def test_a_cluster_level_with_several_shards_turns_sharding_on_over_defaults_that_turn_it_off() -> None:
    configured: ConfiguredCluster = cluster(database={"shards_count": 3})
    defaults: DatabaseDefaults = defaults_checked_on(configured=configured, database=UNSHARDED)

    assert sharding_of(
        defaults.fill_in(cluster=configured, requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE)
    )[:2] == (
        True,
        3,
    )


def test_a_lower_tree_level_turns_sharding_off_under_a_higher_level_that_turns_it_on() -> None:
    configured: ConfiguredCluster = cluster().model_copy(
        update={
            "database_override_levels": [
                DatabaseValues.model_validate(level) for level in [SHARDED, {}, {}, {"sharding": False}]
            ]
        }
    )
    defaults: DatabaseDefaults = defaults_checked_on(configured=configured, database=UNSHARDED)

    assert sharding_of(
        defaults.fill_in(cluster=configured, requested=REQUESTED, kind=DatabaseKind.SINGLE_SITE)
    ) == (
        False,
        1,
        None,
    )


def leveled_cluster(*levels: dict[str, JsonValue]) -> ConfiguredCluster:
    return cluster().model_copy(
        update={"database_override_levels": [DatabaseValues.model_validate(level) for level in levels]}
    )


def filled_on(*, configured: ConfiguredCluster, request: dict[str, JsonValue]) -> NewDatabase:
    defaults: DatabaseDefaults = defaults_checked_on(configured=configured, database=UNSHARDED)
    requested: NewDatabase = NewDatabase.model_validate(
        obj={"name": "orders", "memory_size": 104857600, **request}
    )
    return defaults.fill_in(cluster=configured, requested=requested, kind=DatabaseKind.SINGLE_SITE)


@pytest.mark.parametrize(
    argnames=("levels", "request_values", "expected"),
    argvalues=[
        pytest.param(
            ({"shards_count": 4}, {"sharding": False}),
            {"sharding": True},
            (True, 2, [".*\\{(?<tag>.*)\\}.*"]),
            id="dropped shards take the count of sharding_values",
        ),
        pytest.param(
            ({"shards_count": 4},), {"shards_count": 1}, (False, 1, None), id="one shard sends sharding off"
        ),
        pytest.param(
            ({"sharding": True, "shards_count": 4},),
            {"shards_count": 1},
            (True, 1, [".*\\{(?<tag>.*)\\}.*"]),
            id="one shard keeps the configured sharding",
        ),
        pytest.param(
            ({"shard_key_regex": None},),
            {"shards_count": 3},
            (True, 3, [".*\\{(?<tag>.*)\\}.*"]),
            id="null rules are unset",
        ),
        pytest.param(
            ({"sharding": "false"},),
            {"shards_count": 3},
            (True, 3, [".*\\{(?<tag>.*)\\}.*"]),
            id="text false is false",
        ),
    ],
)
def test_every_sharding_setting_is_sent_explicitly(
    levels: tuple[dict[str, JsonValue], ...],
    request_values: dict[str, JsonValue],
    expected: tuple[object, ...],
) -> None:
    assert sharding_of(filled_on(configured=leveled_cluster(*levels), request=request_values)) == expected


def test_a_level_that_contradicts_itself_stops_startup_even_when_a_lower_level_hides_it() -> None:
    with pytest.raises(expected_exception=ConfigurationError):
        defaults_checked_on(
            configured=leveled_cluster({"sharding": False, "shards_count": 4}, {"sharding": False}),
            database=UNSHARDED,
        )


@pytest.mark.parametrize(
    argnames="sharding_values",
    argvalues=[
        pytest.param({}, id="nothing"),
        pytest.param({"shard_key_regex": [{"regex": "(?<tag>.*)"}]}, id="no count"),
        pytest.param({"shards_count": 2}, id="no rules"),
        pytest.param({**SHARDING_VALUES, "sharding": False}, id="sharding off"),
        pytest.param({**SHARDING_VALUES, "sharding": True}, id="sharding on"),
    ],
)
def test_sharding_values_that_do_not_complete_a_sharded_database_stop_startup(
    sharding_values: dict[str, JsonValue],
) -> None:
    with pytest.raises(expected_exception=ConfigurationError):
        reject_invalid_defaults_on_any_cluster(
            settings=defaults_settings(database={}, sharding_values=sharding_values),
            clusters=[],
        )


def test_active_active_sites_resolve_their_sharding_alike_whatever_their_levels_drop() -> None:
    dropping: ConfiguredCluster = cluster().model_copy(
        update={
            "active_active_database_override_levels": [
                DatabaseValues(shards_count=4),
                DatabaseValues(sharding=False),
            ]
        }
    )
    plain: ConfiguredCluster = cluster()
    defaults: DatabaseDefaults = DatabaseDefaults(
        settings=defaults_settings(database={}, active_active_database=UNSHARDED)
    )
    requested: NewDatabase = NewDatabase(name="orders", memory_size=104857600, sharding=True)

    assert sharding_of(
        defaults.fill_in(cluster=dropping, requested=requested, kind=DatabaseKind.ACTIVE_ACTIVE)
    ) == sharding_of(defaults.fill_in(cluster=plain, requested=requested, kind=DatabaseKind.ACTIVE_ACTIVE))


@pytest.mark.parametrize(
    argnames=("database", "levels"),
    argvalues=[
        pytest.param(
            {"data_persistence": "snapshot"}, ({"aof_policy": None},), id="null policy of another mode"
        ),
        pytest.param(
            {"data_persistence": "aof"},
            ({"aof_policy": "appendfsync-always"}, {"data_persistence": None}),
            id="null mode keeps the mode below",
        ),
    ],
)
def test_persistence_values_left_null_on_a_level_start(
    database: dict[str, JsonValue], levels: tuple[dict[str, JsonValue], ...]
) -> None:
    defaults_checked_on(configured=leveled_cluster(*levels), database=database)


def test_a_startup_error_names_the_set_of_defaults_it_comes_from() -> None:
    with pytest.raises(expected_exception=ConfigurationError, match=r"database_defaults\.active_active"):
        reject_invalid_defaults_on_any_cluster(
            settings=defaults_settings(
                database={}, active_active_database={"sharding": False, "shards_count": 4}
            ),
            clusters=[],
        )


def test_the_crdb_values_of_the_coordinator_beat_the_crdb_defaults() -> None:
    assert DEFAULTS.crdb_settings(cluster=cluster(crdb={"compression": 6}), requested=None).compression == 6


def test_a_requested_crdb_value_beats_the_configured_one() -> None:
    assert (
        DEFAULTS.crdb_settings(
            cluster=cluster(crdb={"compression": 6}), requested=CrdbSpec(compression=1)
        ).compression
        == 1
    )


def test_a_crdb_field_left_out_of_the_request_comes_from_config() -> None:
    assert DEFAULTS.crdb_settings(
        cluster=cluster(crdb={"compression": 6}), requested=CrdbSpec(causal_consistency=True)
    ) == CrdbCreationSettings(causal_consistency=True, encryption=False, compression=6)


@pytest.mark.parametrize(
    argnames=("requested", "sent"),
    argvalues=[
        pytest.param(
            {"data_persistence": "snapshot"},
            {"data_persistence": "snapshot", "snapshot_policy": [{"secs": 3600, "writes": 1}]},
            id="new_mode_gets_its_configured_policy",
        ),
        pytest.param(
            {"data_persistence": "aof", "aof_policy": "appendfsync-always"},
            {"data_persistence": "aof", "aof_policy": "appendfsync-always"},
            id="policy_sent_with_the_mode_wins",
        ),
        pytest.param(
            {"eviction_policy": "allkeys-lru"}, {"eviction_policy": "allkeys-lru"}, id="no_mode_change"
        ),
    ],
)
def test_changes_get_only_the_configured_policy_of_a_new_persistence_mode(
    requested: dict[str, JsonValue], sent: dict[str, JsonValue]
) -> None:
    defaults: DatabaseDefaults = DatabaseDefaults(
        settings=defaults_settings(database={"data_persistence": "aof"})
    )

    filled: DatabaseFields = defaults.fill_in_changes(
        cluster=cluster(),
        changes=DatabaseChanges.model_validate(obj=requested),
        kind=DatabaseKind.SINGLE_SITE,
    )

    assert filled == DatabaseFields.model_validate(obj=sent)


def test_persistence_values_that_name_another_mode_stop_the_startup() -> None:
    settings: DatabaseDefaultsSettings = defaults_settings(
        database={},
        persistence_values={
            "aof": {"data_persistence": "snapshot", "aof_policy": "appendfsync-always"},
            "snapshot": {},
        },
    )

    with pytest.raises(expected_exception=ConfigurationError):
        reject_invalid_defaults_on_any_cluster(settings=settings, clusters=[])


def reject_shards_above_four(*, cluster: ConfiguredCluster) -> None:
    reject_configured_shards_above_limit(
        settings=DatabaseDefaultsSettings.load(), clusters=[cluster], limit=4
    )


def test_a_shards_count_above_the_limit_on_a_cluster_stops_the_service() -> None:
    with pytest.raises(expected_exception=ConfigurationError, match="shards_count 5"):
        reject_shards_above_four(cluster=leveled_cluster({"shards_count": 5}))


@pytest.mark.parametrize(
    argnames="closer_level", argvalues=[{"shards_count": 4}, {"sharding": False}], ids=["lowered", "dropped"]
)
def test_a_shards_count_that_a_closer_level_replaces_is_not_held_to_the_limit(
    closer_level: dict[str, JsonValue],
) -> None:
    reject_shards_above_four(cluster=leveled_cluster({"shards_count": 5}, closer_level))
