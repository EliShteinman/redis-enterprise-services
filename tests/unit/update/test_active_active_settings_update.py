from unittest.mock import MagicMock, create_autospec
from uuid import UUID

import pytest
from pydantic import SecretStr

from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.enums.cluster import ClusterType, Environment
from redis_enterprise_services.exceptions.configuration import ConfigurationError
from redis_enterprise_services.exceptions.planning import ResourceMissingError
from redis_enterprise_services.inventory.configured_cluster import ClusterCredentials, ConfiguredCluster
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_values import DatabaseValues
from redis_enterprise_services.planning.database_size_limits import DatabaseSizeLimits
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_settings_planner import (
    ActiveActiveSettingsPlanner,
)
from redis_enterprise_services.planning.update.crdb_settings_check import CrdbSettingsCheck
from redis_enterprise_services.planning.update.crdb_settings_update import CrdbSettingsUpdate
from redis_enterprise_services.update.active_active_settings_update import (
    ActiveActiveSettingsUpdate,
    PreparedCrdbSettingsUpdate,
)
from redis_enterprise_services.update.requests.update_crdb_settings_request import UpdateCrdbSettingsRequest


def cluster(*, name: str, aof_policy: str) -> ConfiguredCluster:
    return ConfiguredCluster(
        fqdn=name,
        network="net-a",
        environment=Environment.PROD,
        site=name,
        type=ClusterType.GENERIC,
        api_url=f"https://{name}:9443",
        credentials=ClusterCredentials(username="admin", password=SecretStr("secret")),
        default_user_password=SecretStr("default-secret"),
        database_override_levels=[],
        active_active_database_override_levels=[
            DatabaseValues.model_validate(obj={"data_persistence": "aof", "aof_policy": aof_policy})
        ],
    )


@pytest.fixture
def tree_check() -> MagicMock:
    return create_autospec(spec=CrdbTreeCheck, instance=True)


@pytest.fixture
def settings_check() -> MagicMock:
    return create_autospec(spec=CrdbSettingsCheck, instance=True)


def kind_with(
    *, policies: tuple[str, str], tree_check: MagicMock, settings_check: MagicMock
) -> ActiveActiveSettingsUpdate:
    return ActiveActiveSettingsUpdate(
        clusters=[
            cluster(name=name, aof_policy=policy) for name, policy in zip(("a", "b"), policies, strict=True)
        ],
        size_limits=DatabaseSizeLimits(limits=RequestLimitsSettings()),
        database_defaults=DatabaseDefaults(settings=DatabaseDefaultsSettings.load()),
        tree_check=tree_check,
        settings_check=settings_check,
        planner=create_autospec(spec=ActiveActiveSettingsPlanner, instance=True),
    )


def request_changing(*, changes: CrdbChanges) -> UpdateCrdbSettingsRequest:
    return UpdateCrdbSettingsRequest(
        crdb=CrdbTree(
            crdb_guid=UUID("d71cefce-4e31-41fd-b654-37cbb2f39a01"),
            name="orders",
            sites=[
                SiteTree(cluster="a", instance_id=1, db_uid=3),
                SiteTree(cluster="b", instance_id=2, db_uid=5),
            ],
        ),
        changes=changes,
    )


EVERY_SECOND: str = "appendfsync-every-sec"
ALWAYS: str = "appendfsync-always"


def test_a_new_persistence_mode_brings_its_configured_policy_and_the_crdb_settings_stay_apart(
    tree_check: MagicMock, settings_check: MagicMock
) -> None:
    kind: ActiveActiveSettingsUpdate = kind_with(
        policies=(ALWAYS, ALWAYS), tree_check=tree_check, settings_check=settings_check
    )

    update: CrdbSettingsUpdate = kind.prepare(
        request=request_changing(changes=CrdbChanges(data_persistence="aof", compression=6))
    ).update

    assert (update.settings.database.filled_field_names(), update.settings.database.aof_policy) == (
        ["data_persistence", "aof_policy"],
        ALWAYS,
    )
    assert update.settings.crdb == CrdbValues(compression=6)


def test_sites_whose_configured_policies_differ_are_refused(
    tree_check: MagicMock, settings_check: MagicMock
) -> None:
    kind: ActiveActiveSettingsUpdate = kind_with(
        policies=(ALWAYS, EVERY_SECOND), tree_check=tree_check, settings_check=settings_check
    )

    with pytest.raises(expected_exception=ConfigurationError, match="aof_policy"):
        kind.prepare(request=request_changing(changes=CrdbChanges(data_persistence="aof")))


def test_settings_are_not_read_when_the_tree_does_not_match(
    tree_check: MagicMock, settings_check: MagicMock
) -> None:
    kind: ActiveActiveSettingsUpdate = kind_with(
        policies=(ALWAYS, ALWAYS), tree_check=tree_check, settings_check=settings_check
    )
    prepared: PreparedCrdbSettingsUpdate = kind.prepare(
        request=request_changing(changes=CrdbChanges(compression=6))
    )
    tree_check.ensure_exactly_the_tree.side_effect = ResourceMissingError(message="gone", resources=[])

    with pytest.raises(expected_exception=ResourceMissingError):
        kind.check_before_start(prepared=prepared)

    settings_check.ensure_reachable.assert_not_called()
