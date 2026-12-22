from pydantic import JsonValue

from redis_enterprise_services.consts.crdbs import (
    CAUSAL_CONSISTENCY_FIELD,
    COMPRESSION_FIELD,
    ENCRYPTION_FIELD,
)
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.dtos.cluster.crdb_bodies import Crdb
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.crdb_changes import CrdbChanges
from redis_enterprise_services.planning.spec.database_tree import CrdbTree, SiteTree
from redis_enterprise_services.planning.update.database_settings_check import current_settings_of
from redis_enterprise_services.planning.update.settings_changes import (
    CurrentSettings,
    ensure_reachable_changes,
)
from redis_enterprise_services.planning.update.sites_comparison import (
    LOCAL_FIELDS,
    SiteSettings,
    ensure_sites_hold_the_stored_settings,
)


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
            current=shared_settings(crdb=crdb, uid=tree.sites[0].db_uid, local=site_settings[0]),
            changes=changes,
        )

    def _settings_on(self, *, site: Site, tree: SiteTree) -> SiteSettings:
        values: dict[str, JsonValue] = (
            self._database_fields.open(address=site.address)
            .read_fields(uid=tree.db_uid, field_names=list(LOCAL_FIELDS))
            .values
        )
        return SiteSettings(cluster_url=site.address.api_url, instance_id=tree.instance_id, values=values)


def shared_settings(*, crdb: Crdb, uid: int, local: SiteSettings) -> CurrentSettings:
    values: dict[str, JsonValue] = {
        **local.values,
        CAUSAL_CONSISTENCY_FIELD: crdb.causal_consistency,
        ENCRYPTION_FIELD: crdb.encryption,
        COMPRESSION_FIELD: crdb.instances[0].compression,
    }
    return current_settings_of(uid=uid, values=values).model_copy(update={"can_become_sharded": False})
