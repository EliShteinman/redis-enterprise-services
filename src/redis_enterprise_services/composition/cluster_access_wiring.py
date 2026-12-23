import requests

from redis_enterprise_services.cluster.cluster_client_api_caller import ClusterClientApiCaller
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster_client.client import ClusterClient, session_without_cookies
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    ActionSettings,
    CrdbTaskSettings,
    DatabaseSettings,
)
from redis_enterprise_services.config.service.cluster_client_settings import ClusterClientSettings
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.databases.supported_versions_reader import SupportedVersionsReader
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.resources.action_completion_waiter import ActionCompletionWaiter
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling


class ClusterAccessWiring:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        database_settings: DatabaseSettings,
        crdb_task_settings: CrdbTaskSettings,
        deadline_polling: DeadlinePolling,
    ) -> None:
        self.cluster_client_session: requests.Session = session_without_cookies()
        self.connections: ClusterConnections = ClusterConnections(
            credentials_by_api_url={cluster.api_url: cluster.credentials for cluster in clusters},
            cluster_api_caller=ClusterClientApiCaller(
                cluster_client=ClusterClient(
                    settings=ClusterClientSettings.load(), session=self.cluster_client_session
                )
            ),
        )
        self.database_fields: DatabaseFieldsRepositoryOpener = DatabaseFieldsRepositoryOpener(
            connections=self.connections
        )
        read_again_polling: ReadAgainPolling = ReadAgainPolling(deadline_polling=deadline_polling)
        status_polling: StatusPolling = StatusPolling(read_again_polling=read_again_polling)
        self.database_waiter: PollingDatabaseWaiter = PollingDatabaseWaiter(
            read_again_polling=read_again_polling,
            status_polling=status_polling,
            settings=database_settings,
            fields_repositories=self.database_fields,
        )
        self.action_waiter: ActionCompletionWaiter = ActionCompletionWaiter(
            action_waiter=PollingActionWaiter(status_polling=status_polling, wait=ActionSettings.load().wait),
            connections=self.connections,
        )
        self.database_upgrade_waiter: ActionCompletionWaiter = ActionCompletionWaiter(
            action_waiter=PollingActionWaiter(
                status_polling=status_polling, wait=database_settings.upgrade_wait
            ),
            connections=self.connections,
        )
        self.supported_versions: SupportedVersionsReader = SupportedVersionsReader(
            connections=self.connections
        )
        self.crdb_tasks: CrdbTasks = CrdbTasks(
            status_polling=status_polling, settings=crdb_task_settings, connections=self.connections
        )
