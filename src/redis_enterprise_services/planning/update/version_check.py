from typing import ClassVar

from pydantic import BaseModel, ConfigDict, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.consts.databases import DATABASE_ACTIVE_STATUS
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.supported_versions_reader import SupportedVersionsReader
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.exceptions.base import ErrorField, ErrorResource
from redis_enterprise_services.exceptions.planning import (
    InvalidChangeError,
    ResourceNotReadyError,
    ValueAlreadyHeldError,
)
from redis_enterprise_services.models.redis_version import RedisVersion, release_of

VERSION_FIELD: str = "version"


class DatabaseOnSite(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int


class HeldVersion(BaseModel):
    version: str
    status: str


class SiteVersion(BaseModel):
    database: DatabaseOnSite
    held: HeldVersion

    @property
    def release(self) -> tuple[int, ...]:
        return release_of(version=self.held.version)


HELD_VERSION_ADAPTER: TypeAdapter[HeldVersion] = TypeAdapter(type=HeldVersion)


class VersionCheck:
    def __init__(
        self,
        *,
        database_fields: DatabaseFieldsRepositoryOpener,
        supported_versions: SupportedVersionsReader,
    ) -> None:
        self._database_fields: DatabaseFieldsRepositoryOpener = database_fields
        self._supported_versions: SupportedVersionsReader = supported_versions

    def ensure_upgradable(
        self, *, database_name: str, databases: list[DatabaseOnSite], version: RedisVersion
    ) -> None:
        sites: list[SiteVersion] = [self._version_on(database=database) for database in databases]
        ensure_above_the_held_versions(database_name=database_name, sites=sites, version=version)
        self._ensure_supported(database_name=database_name, sites=sites, version=version)
        ensure_active(database_name=database_name, sites=sites)

    def _version_on(self, *, database: DatabaseOnSite) -> SiteVersion:
        held: HeldVersion = parse_cluster_body(
            body=self._database_fields.open(address=database.cluster)
            .read(uid=database.uid)
            .values.model_dump(mode="json"),
            adapter=HELD_VERSION_ADAPTER,
            message_prefix=f"database {database.uid} answered without a readable version",
        )
        return SiteVersion(database=database, held=held)

    def _ensure_supported(
        self, *, database_name: str, sites: list[SiteVersion], version: RedisVersion
    ) -> None:
        for site in sites:
            address: ClusterAddress = site.database.cluster
            if not self._supported_versions.is_supported_on_every_node(address=address, version=version):
                raise InvalidChangeError(
                    message=f"database {database_name} cannot be upgraded to {version}: "
                    f"cluster {address.api_url} does not support this version",
                    fields=[version_field(site=site, version=version)],
                )


def ensure_above_the_held_versions(
    *, database_name: str, sites: list[SiteVersion], version: RedisVersion
) -> None:
    newest: SiteVersion = max(sites, key=lambda site: site.release)
    oldest: SiteVersion = min(sites, key=lambda site: site.release)
    target: tuple[int, ...] = release_of(version=version)
    if target < newest.release:
        raise InvalidChangeError(
            message=f"database {database_name} is on Redis {newest.held.version}, and Redis does not "
            f"go back to {version}",
            fields=[version_field(site=newest, version=version)],
        )
    if target == oldest.release:
        raise ValueAlreadyHeldError(
            message=f"database {database_name} is already on Redis {version}",
            fields=[version_field(site=oldest, version=version)],
        )


def ensure_active(*, database_name: str, sites: list[SiteVersion]) -> None:
    not_active: list[SiteVersion] = [site for site in sites if site.held.status != DATABASE_ACTIVE_STATUS]
    if not_active:
        raise ResourceNotReadyError(
            message=f"database {database_name} is not active: "
            f"{[f'{site.database.cluster.api_url} is {site.held.status}' for site in not_active]}",
            resources=[
                ErrorResource(
                    cluster_url=site.database.cluster.api_url,
                    resource_type=ClusterResourceKind.DATABASE,
                    uid=site.database.uid,
                    name=database_name,
                )
                for site in not_active
            ],
        )


def version_field(*, site: SiteVersion, version: RedisVersion) -> ErrorField:
    return ErrorField(field=VERSION_FIELD, current=site.held.version, requested=version)
