from unittest.mock import MagicMock, create_autospec

import pytest

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.supported_versions_reader import SupportedVersionsReader
from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields
from redis_enterprise_services.dtos.cluster.database_fields_snapshot import DatabaseFieldsSnapshot
from redis_enterprise_services.exceptions.base import RedisEnterpriseServicesError
from redis_enterprise_services.exceptions.planning import (
    InvalidChangeError,
    ResourceNotReadyError,
    ValueAlreadyHeldError,
)
from redis_enterprise_services.planning.update.version_check import VersionCheck
from redis_enterprise_services.steps.crdb.local_database import LocalDatabase

SITES: list[LocalDatabase] = [
    LocalDatabase(cluster=ClusterAddress(network="net-a", api_url=f"https://{site}:9443"), db_uid=3)
    for site in ("cluster-a", "cluster-b")
]


def check_over(
    *, versions: tuple[str, str], statuses: tuple[str, str] = ("active", "active"), supported: bool = True
) -> VersionCheck:
    database_fields: MagicMock = create_autospec(spec=DatabaseFieldsRepositoryOpener, instance=True)
    database_fields.open.return_value.read.side_effect = [
        DatabaseFieldsSnapshot(values=DatabaseFields(version=version, status=status), cluster_state_id=7)
        for version, status in zip(versions, statuses, strict=True)
    ]
    supported_versions: MagicMock = create_autospec(spec=SupportedVersionsReader, instance=True)
    supported_versions.is_supported_on_every_node.return_value = supported
    return VersionCheck(database_fields=database_fields, supported_versions=supported_versions)


@pytest.mark.parametrize(
    argnames=("check", "version", "raised"),
    argvalues=[
        pytest.param(check_over(versions=("8.4.0", "8.6.2")), "8.4", InvalidChangeError, id="one_site_above"),
        pytest.param(check_over(versions=("8.6.2", "8.6.2")), "8.6", ValueAlreadyHeldError, id="all_there"),
        pytest.param(
            check_over(versions=("8.4.0", "8.4.0"), supported=False), "8.6", InvalidChangeError, id="unknown"
        ),
        pytest.param(
            check_over(versions=("8.4.0", "8.4.0"), statuses=("active", "recovery")),
            "8.6",
            ResourceNotReadyError,
            id="one_site_not_active",
        ),
    ],
)
def test_an_upgrade_that_cannot_work_is_refused(
    check: VersionCheck, version: str, raised: type[RedisEnterpriseServicesError]
) -> None:
    with pytest.raises(expected_exception=raised):
        check.ensure_upgradable(database_name="orders", databases=SITES, version=version)


@pytest.mark.parametrize(
    argnames=("versions", "version"),
    argvalues=[
        pytest.param(("8.6.2", "8.4.0"), "8.6", id="only_one_site_was_upgraded_before"),
        pytest.param(("8.4.0", "8.4.0"), "8.10", id="versions_compare_as_numbers"),
    ],
)
def test_an_upgrade_that_at_least_one_site_needs_is_allowed(versions: tuple[str, str], version: str) -> None:
    check_over(versions=versions).ensure_upgradable(database_name="orders", databases=SITES, version=version)
