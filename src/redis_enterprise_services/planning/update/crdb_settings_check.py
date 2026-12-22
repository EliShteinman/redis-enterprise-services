from pydantic import JsonValue, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.models.crdb_values import CrdbValues
from redis_enterprise_services.models.database_settings import LocalCrdbDatabaseSettings
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.update.database_settings_check import current_settings_of
from redis_enterprise_services.planning.update.settings_changes import (
    CurrentSettings,
    ensure_reachable_changes,
)
from redis_enterprise_services.planning.update.sites_comparison import (
    SiteSettings,
    ensure_sites_hold_the_stored_settings,
)

LOCAL_SETTINGS: TypeAdapter[LocalCrdbDatabaseSettings] = TypeAdapter(type=LocalCrdbDatabaseSettings)


class CrdbSettingsCheck:
    def __init__(
        self, *, crdbs: CrdbRepositoryOpener, database_fields: DatabaseFieldsRepositoryOpener
    ) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._database_fields: DatabaseFieldsRepositoryOpener = database_fields

    def ensure_reachable(self, *, sites: Sites, tree: CrdbTree, changes: CrdbChanges) -> None:
        crdb: Crdb = self._crdbs.open(address=sites.coordinator.address).read(guid=str(tree.crdb_guid))
        site_settings: list[SiteSettings] = [
            self._settings_on(site=site, tree=site_tree) for site, site_tree in sites.placed(trees=tree.sites)
        ]
        ensure_sites_hold_the_stored_settings(database_name=tree.name, crdb=crdb, sites=site_settings)
        ensure_reachable_changes(
            database_name=tree.name,
            current=shared_settings(crdb=crdb, uid=tree.sites[0].db_uid, database=site_settings[0].database),
            changes=changes,
        )

    def _settings_on(self, *, site: Site, tree: SiteTree) -> SiteSettings:
        body: dict[str, JsonValue] = (
            self._database_fields.open(address=site.address).read(uid=tree.db_uid).values
        )
        return SiteSettings(
            cluster_url=site.address.api_url,
            instance_id=tree.instance_id,
            database=parse_cluster_body(
                body=body,
                adapter=LOCAL_SETTINGS,
                message_prefix=f"database {tree.db_uid} answered without readable settings",
            ),
        )


def shared_settings(*, crdb: Crdb, uid: int, database: LocalCrdbDatabaseSettings) -> CurrentSettings:
    crdb_values: CrdbValues = CrdbValues(
        causal_consistency=crdb.causal_consistency,
        encryption=crdb.encryption,
        compression=crdb.instances[0].compression,
    )
    return current_settings_of(
        uid=uid, values={**database.model_dump(mode="json"), **crdb_values.model_dump(mode="json")}
    ).model_copy(update={"can_become_sharded": False})
