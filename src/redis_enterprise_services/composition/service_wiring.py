import time

from redis_enterprise_services.composition.background_wiring import BackgroundWiring
from redis_enterprise_services.composition.cluster_access_wiring import ClusterAccessWiring
from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.composition.config_checks import reject_inconsistent_config
from redis_enterprise_services.composition.creation_wiring import CreationWiring
from redis_enterprise_services.composition.deletion_wiring import DeletionWiring
from redis_enterprise_services.composition.permissions_update_wiring import PermissionsUpdateWiring
from redis_enterprise_services.composition.settings_update_wiring import SettingsUpdateWiring
from redis_enterprise_services.composition.site_change_wiring import SiteChangeWiring
from redis_enterprise_services.composition.state_wiring import StateWiring
from redis_enterprise_services.composition.upgrade_wiring import UpgradeWiring
from redis_enterprise_services.config.clusters.configured_clusters import (
    cluster_tree_from_files,
    configured_clusters,
)
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    CrdbSettings,
    CrdbTaskSettings,
    DatabaseSettings,
)
from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling
from redis_enterprise_services.timing.sleep import sleep_for


class ServiceWiring:
    def __init__(self) -> None:
        clusters: list[ConfiguredCluster] = configured_clusters(tree=cluster_tree_from_files())
        reject_inconsistent_config(clusters=clusters)
        liveness: LivenessSettings = LivenessSettings.load()
        database_settings: DatabaseSettings = DatabaseSettings.load()
        crdb_task_settings: CrdbTaskSettings = CrdbSettings.load().task
        deadline_polling: DeadlinePolling = DeadlinePolling(monotonic=time.monotonic, sleep=sleep_for)
        self._state: StateWiring = StateWiring(liveness=liveness, deadline_polling=deadline_polling)
        self._background: BackgroundWiring = BackgroundWiring(liveness=liveness, state=self._state)
        self._access: ClusterAccessWiring = ClusterAccessWiring(
            clusters=clusters,
            database_settings=database_settings,
            crdb_task_settings=crdb_task_settings,
            deadline_polling=deadline_polling,
        )
        parts: CommandParts = CommandParts(
            clusters=clusters,
            access=self._access,
            database_settings=database_settings,
            crdb_task_settings=crdb_task_settings,
        )
        starters: CommandStarters = CommandStarters(
            saga_executor=self._state.saga_executor,
            operation_store=self._state.operation_store,
            operation_starter=self._background.operation_starter,
        )
        self.operation_store: RedisOperationStore = self._state.operation_store
        self.creation: CreationWiring = CreationWiring(parts=parts, starters=starters)
        self.deletion: DeletionWiring = DeletionWiring(parts=parts, starters=starters)
        self.permissions_update: PermissionsUpdateWiring = PermissionsUpdateWiring(
            parts=parts, starters=starters
        )
        self.site_change: SiteChangeWiring = SiteChangeWiring(parts=parts, starters=starters)
        self.settings_update: SettingsUpdateWiring = SettingsUpdateWiring(parts=parts, starters=starters)
        self.upgrade: UpgradeWiring = UpgradeWiring(parts=parts, starters=starters)

    def start(self) -> None:
        self._background.start()

    def stop(self) -> None:
        self._background.stop()
        self._access.cluster_client_session.close()
        self._state.redis_client.close()
