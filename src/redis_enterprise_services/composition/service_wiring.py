import time

import requests
from redis import Redis

from redis_enterprise_services.background.periodic_thread import PeriodicThread
from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.cluster.cluster_client_api_caller import ClusterClientApiCaller
from redis_enterprise_services.cluster.cluster_connections import ClusterConnections
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.cluster_client.client import ClusterClient, session_without_cookies
from redis_enterprise_services.cluster_failures.cluster_failure_classifier import ClusterFailureClassifier
from redis_enterprise_services.commands.command_execution import CommandExecution
from redis_enterprise_services.commands.command_kind import CommandKind
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.outcome_translator import OutcomeTranslator
from redis_enterprise_services.composition.config_checks import reject_inconsistent_config
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.composition.resource_repository_openers import ResourceRepositoryOpeners
from redis_enterprise_services.config.clusters.cluster_tree import (
    cluster_tree_from_files,
    configured_clusters,
)
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.config.defaults.naming_settings import NamingSettings
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import (
    ActionSettings,
    CrdbSettings,
    CrdbTaskSettings,
    DatabaseSettings,
)
from redis_enterprise_services.config.service.background_settings import BackgroundSettings
from redis_enterprise_services.config.service.cluster_client_settings import ClusterClientSettings
from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.config.service.state_settings import StateSettings
from redis_enterprise_services.consts.redis_names import DATABASE_NAME_LIMIT
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.creation.active_active_creation import (
    ActiveActiveCreation,
    ActiveActiveDatabaseCreation,
)
from redis_enterprise_services.creation.single_site_creation import (
    SingleSiteCreation,
    SingleSiteDatabaseCreation,
)
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.database_to_create import DatabaseToCreate
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.deletion.active_active_deletion import (
    ActiveActiveDatabaseDeletion,
    ActiveActiveDeletion,
)
from redis_enterprise_services.deletion.single_site_deletion import (
    SingleSiteDatabaseDeletion,
    SingleSiteDeletion,
)
from redis_enterprise_services.enums.cluster import RoleManagement
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.liveness.in_process_operation_heartbeats import InProcessOperationHeartbeats
from redis_enterprise_services.models.name_limit import NameLimit
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.planning.creation.active_active_creation_planner import (
    ActiveActiveCreationPlanner,
)
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    name_listers_counting_crdb_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules, SpecRules
from redis_enterprise_services.planning.creation.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.deletion.active_active_deletion_planner import (
    ActiveActiveDeletionPlanner,
)
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
)
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.recovery.abandoned_sweep import AbandonedSweep
from redis_enterprise_services.resources.action_completion_waiter import ActionCompletionWaiter
from redis_enterprise_services.resources.creation_body_builder import CreationBodyBuilder
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.saga.engine.compensator import Compensator
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.engine.step_runner import StepRunner
from redis_enterprise_services.state.abandoned.redis_abandoned_candidates import RedisAbandonedCandidates
from redis_enterprise_services.state.abandoned.redis_abandoned_finalizer import RedisAbandonedFinalizer
from redis_enterprise_services.state.abandoned.redis_stored_saga_reader import RedisStoredSagaReader
from redis_enterprise_services.state.redis_client import build_redis_client
from redis_enterprise_services.state.redis_heartbeat_store import RedisHeartbeatStore
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore
from redis_enterprise_services.state.redis_saga_lock import RedisSagaLock
from redis_enterprise_services.state.redis_saga_record_store import RedisSagaRecordStore
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbStep
from redis_enterprise_services.steps.crdb.find_local_crdb_instance import FindLocalCrdbInstanceStep
from redis_enterprise_services.steps.crdb.read_crdb import ReadCrdbStep
from redis_enterprise_services.steps.crdb.update_crdb_instances import UpdateCrdbInstancesStep
from redis_enterprise_services.steps.create_resource import CreateResourceStep
from redis_enterprise_services.steps.delete_database import DeleteDatabaseStep
from redis_enterprise_services.steps.delete_resource import DeleteResourceStep
from redis_enterprise_services.steps.permissions.read_permissions import ReadPermissionsStep
from redis_enterprise_services.steps.permissions.set_user_password import SetUserPasswordStep
from redis_enterprise_services.steps.permissions.update_acl import UpdateAclStep
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling
from redis_enterprise_services.timing.sleep import sleep_for
from redis_enterprise_services.update.active_active_permissions_update import (
    ActiveActiveDatabasePermissionsUpdate,
    ActiveActivePermissionsUpdate,
)
from redis_enterprise_services.update.single_site_permissions_update import (
    SingleSiteDatabasePermissionsUpdate,
    SingleSitePermissionsUpdate,
)

OPERATION_HEARTBEAT_THREAD_NAME: str = "operation heartbeat"
ABANDONED_SWEEP_THREAD_NAME: str = "abandoned operations sweep"


class ServiceWiring:
    def __init__(self) -> None:
        self._clusters: list[ConfiguredCluster] = configured_clusters(tree=cluster_tree_from_files())
        reject_inconsistent_config(clusters=self._clusters)
        self._database_settings: DatabaseSettings = DatabaseSettings.load()
        self._crdb_task_settings: CrdbTaskSettings = CrdbSettings.load().task
        self._liveness: LivenessSettings = LivenessSettings.load()
        self._deadline_polling: DeadlinePolling = DeadlinePolling(monotonic=time.monotonic, sleep=sleep_for)
        self._wire_state()
        self._wire_background()
        self._wire_cluster_access()
        self._wire_commands()

    def start(self) -> None:
        self._heartbeat_thread.start()
        self._abandoned_sweep_thread.start()

    def stop(self) -> None:
        self._abandoned_sweep_thread.stop()
        self._task_runner.close()
        self._heartbeat_thread.stop()
        self._cluster_client_session.close()
        self._redis_client.close()

    def _wire_state(self) -> None:
        state: StateSettings = StateSettings.load()
        keys: RedisKeys = RedisKeys(key_prefix=state.key_prefix)
        self._redis_client: Redis = build_redis_client(settings=state)
        self.operation_store: RedisOperationStore = RedisOperationStore(
            client=self._redis_client,
            keys=keys,
            finished_record_ttl=state.finished_ttl,
            heartbeat_ttl=self._liveness.heartbeat_ttl,
        )
        self._heartbeat_store: RedisHeartbeatStore = RedisHeartbeatStore(
            client=self._redis_client, keys=keys, heartbeat_ttl=self._liveness.heartbeat_ttl
        )
        self._saga_executor: SagaExecutor = self._build_saga_executor(keys=keys, state=state)
        self._abandoned_sweep: AbandonedSweep = self._build_abandoned_sweep(keys=keys, state=state)

    def _build_saga_executor(self, *, keys: RedisKeys, state: StateSettings) -> SagaExecutor:
        saga: SagaSettings = SagaSettings.load()
        classifier: ClusterFailureClassifier = ClusterFailureClassifier()
        return SagaExecutor(
            record_writer=RedisSagaRecordStore(
                client=self._redis_client, keys=keys, finished_record_ttl=state.finished_ttl
            ),
            lock=RedisSagaLock(
                client=self._redis_client,
                keys=keys,
                settings=state.lock,
                deadline_polling=self._deadline_polling,
            ),
            runner=StepRunner(settings=saga, classifier=classifier, sleep=sleep_for),
            compensator=Compensator(settings=saga, classifier=classifier, sleep=sleep_for),
        )

    def _build_abandoned_sweep(self, *, keys: RedisKeys, state: StateSettings) -> AbandonedSweep:
        return AbandonedSweep(
            candidates=RedisAbandonedCandidates(client=self._redis_client, keys=keys),
            saga_reader=RedisStoredSagaReader(client=self._redis_client, keys=keys),
            finalizer=RedisAbandonedFinalizer(
                client=self._redis_client, keys=keys, finished_record_ttl=state.finished_ttl
            ),
        )

    def _wire_background(self) -> None:
        self._task_runner: ThreadPoolTaskRunner = ThreadPoolTaskRunner(settings=BackgroundSettings.load())
        self._operation_heartbeats: InProcessOperationHeartbeats = InProcessOperationHeartbeats(
            heartbeat_store=self._heartbeat_store
        )
        self._heartbeat_thread: PeriodicThread = PeriodicThread(
            name=OPERATION_HEARTBEAT_THREAD_NAME,
            interval=self._liveness.heartbeat_interval,
            task=self._operation_heartbeats.mark_tracked_alive,
        )
        self._abandoned_sweep_thread: PeriodicThread = PeriodicThread(
            name=ABANDONED_SWEEP_THREAD_NAME,
            interval=self._liveness.abandoned_sweep_interval,
            task=self._abandoned_sweep.sweep,
        )

    def _wire_cluster_access(self) -> None:
        self._cluster_client_session: requests.Session = session_without_cookies()
        self._cluster_connections: ClusterConnections = ClusterConnections(
            credentials_by_api_url={cluster.api_url: cluster.credentials for cluster in self._clusters},
            cluster_api_caller=ClusterClientApiCaller(
                cluster_client=ClusterClient(
                    settings=ClusterClientSettings.load(), session=self._cluster_client_session
                )
            ),
        )
        self._database_fields: DatabaseFieldsRepositoryOpener = DatabaseFieldsRepositoryOpener(
            connections=self._cluster_connections
        )
        read_again_polling: ReadAgainPolling = ReadAgainPolling(deadline_polling=self._deadline_polling)
        status_polling: StatusPolling = StatusPolling(read_again_polling=read_again_polling)
        self._database_waiter: PollingDatabaseWaiter = PollingDatabaseWaiter(
            read_again_polling=read_again_polling,
            status_polling=status_polling,
            settings=self._database_settings,
            fields_repositories=self._database_fields,
        )
        self._action_waiter: ActionCompletionWaiter = ActionCompletionWaiter(
            action_waiter=PollingActionWaiter(status_polling=status_polling, settings=ActionSettings.load()),
            connections=self._cluster_connections,
        )
        self._crdb_tasks: CrdbTasks = CrdbTasks(
            status_polling=status_polling,
            settings=self._crdb_task_settings,
            connections=self._cluster_connections,
        )

    def _wire_commands(self) -> None:
        user_resources: UserResourcesSettings = UserResourcesSettings.load()
        resource_naming: UserResourceNaming = UserResourceNaming(settings=user_resources)
        resource_kinds: ResourceKinds = ResourceKinds(default_tags=self._database_settings.default_tags)
        repositories: ResourceRepositoryOpeners = ResourceRepositoryOpeners(
            connections=self._cluster_connections, kinds=resource_kinds
        )
        crdbs: CrdbRepositoryOpener = CrdbRepositoryOpener(
            connections=self._cluster_connections,
            database_body_builder=resource_kinds.database.build_body,
            task_settings=self._crdb_task_settings,
        )
        database_defaults: DatabaseDefaults = DatabaseDefaults(settings=DatabaseDefaultsSettings.load())
        spec_rules: SpecRules = self._spec_rules(resource_naming=resource_naming)
        name_availability: NameAvailability = NameAvailability(
            list_names_by_kind=name_listers_counting_crdb_names(
                repositories=repositories.by_cluster_resource_kind, crdbs=crdbs
            ),
        )
        steps: CreationSteps = self._creation_steps(
            repositories=repositories, role_management=user_resources.role_management
        )
        active_active_steps: ActiveActiveSteps = self._active_active_steps(
            crdbs=crdbs, database_body_builder=resource_kinds.database.build_body
        )
        single_site: SingleSiteCreation = SingleSiteCreation(
            spec_rules=spec_rules,
            resource_naming=resource_naming,
            clusters=self._clusters,
            database_defaults=database_defaults,
            name_availability=name_availability,
            planner=SingleSiteCreationPlanner(resource_naming=resource_naming, steps=steps),
        )
        active_active: ActiveActiveCreation = ActiveActiveCreation(
            spec_rules=spec_rules,
            resource_naming=resource_naming,
            clusters=self._clusters,
            database_defaults=database_defaults,
            name_availability=name_availability,
            planner=ActiveActiveCreationPlanner(
                resource_naming=resource_naming,
                database_defaults=database_defaults,
                steps=steps,
                active_active_steps=active_active_steps,
            ),
        )
        operation_starter: OperationStarter = self._operation_starter()
        self.database_creation: SingleSiteDatabaseCreation = self._command_starter_of(
            kind=single_site, operation_starter=operation_starter
        )
        self.crdb_creation: ActiveActiveDatabaseCreation = self._command_starter_of(
            kind=active_active, operation_starter=operation_starter
        )
        self._wire_permissions_update(
            resource_naming=resource_naming,
            repositories=repositories,
            operation_starter=operation_starter,
            creation_steps=steps,
            name_availability=name_availability,
            active_active_steps=active_active_steps,
            crdbs=crdbs,
        )
        self._wire_database_deletion(
            resource_naming=resource_naming,
            repositories=repositories,
            crdbs=crdbs,
            operation_starter=operation_starter,
        )

    def _spec_rules(self, *, resource_naming: UserResourceNaming) -> SpecRules:
        return SpecRules(
            database_name_limit=NameLimit(
                pattern=DATABASE_NAME_LIMIT.pattern, max_length=NamingSettings.load().database.max_length
            ),
            resource_naming=resource_naming,
        )

    def _creation_steps(
        self, *, repositories: ResourceRepositoryOpeners, role_management: RoleManagement
    ) -> CreationSteps:
        return CreationSteps(
            create_database=CreateResourceStep(
                repositories=repositories.database, completion_waiter=self._database_waiter
            ),
            create_acl=CreateResourceStep(
                repositories=repositories.acl, completion_waiter=self._action_waiter
            ),
            create_role=CreateResourceStep(
                repositories=repositories.role, completion_waiter=self._action_waiter
            ),
            create_user=CreateResourceStep(
                repositories=repositories.user, completion_waiter=self._action_waiter
            ),
            update_database=UpdateDatabaseStep(
                repositories=self._database_fields, activation_waiter=self._database_waiter
            ),
            read_database=ReadDatabaseStep(repositories=self._database_fields),
            role_management=role_management,
        )

    def _active_active_steps(
        self, *, crdbs: CrdbRepositoryOpener, database_body_builder: CreationBodyBuilder[DatabaseToCreate]
    ) -> ActiveActiveSteps:
        return ActiveActiveSteps(
            create_crdb=CreateCrdbStep(
                crdbs=crdbs,
                crdb_tasks=self._crdb_tasks,
                crdb_deletion=CrdbDeletion(crdbs=crdbs, crdb_tasks=self._crdb_tasks),
            ),
            find_local_instance=FindLocalCrdbInstanceStep(
                crdbs=crdbs, activation_waiter=self._database_waiter
            ),
            update_instances=UpdateCrdbInstancesStep(crdbs=crdbs, crdb_tasks=self._crdb_tasks),
            read_crdb=ReadCrdbStep(crdbs=crdbs),
            database_body_builder=database_body_builder,
        )

    def _command_starter_of[TRequest, TPrepared](
        self, *, kind: CommandKind[TRequest, TPrepared], operation_starter: OperationStarter
    ) -> CommandStarter[TRequest, TPrepared]:
        return CommandStarter(
            kind=kind,
            execution=CommandExecution(
                kind=kind,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=kind),
                operation_store=self.operation_store,
            ),
            operation_starter=operation_starter,
        )

    def _operation_starter(self) -> OperationStarter:
        return OperationStarter(
            store=self.operation_store,
            task_runner=self._task_runner,
            operation_heartbeats=self._operation_heartbeats,
        )

    def _wire_database_deletion(
        self,
        *,
        resource_naming: UserResourceNaming,
        repositories: ResourceRepositoryOpeners,
        crdbs: CrdbRepositoryOpener,
        operation_starter: OperationStarter,
    ) -> None:
        tree_check: DatabaseTreeCheck = self._database_tree_check(
            resource_naming=resource_naming, repositories=repositories
        )
        site_planner: SingleSiteDeletionPlanner = self._single_site_deletion_planner(
            resource_naming=resource_naming, repositories=repositories
        )
        single_site: SingleSiteDeletion = SingleSiteDeletion(
            clusters=self._clusters, tree_check=tree_check, planner=site_planner
        )
        active_active: ActiveActiveDeletion = ActiveActiveDeletion(
            clusters=self._clusters,
            tree_check=CrdbTreeCheck(crdbs=crdbs, database_tree_check=tree_check),
            planner=ActiveActiveDeletionPlanner(
                delete_crdb=DeleteCrdbStep(
                    crdb_deletion=CrdbDeletion(crdbs=crdbs, crdb_tasks=self._crdb_tasks),
                    databases=repositories.database,
                ),
                site_planner=site_planner,
            ),
        )
        self.database_deletion: SingleSiteDatabaseDeletion = self._command_starter_of(
            kind=single_site, operation_starter=operation_starter
        )
        self.crdb_deletion: ActiveActiveDatabaseDeletion = self._command_starter_of(
            kind=active_active, operation_starter=operation_starter
        )

    def _wire_permissions_update(
        self,
        *,
        resource_naming: UserResourceNaming,
        repositories: ResourceRepositoryOpeners,
        operation_starter: OperationStarter,
        creation_steps: CreationSteps,
        name_availability: NameAvailability,
        active_active_steps: ActiveActiveSteps,
        crdbs: CrdbRepositoryOpener,
    ) -> None:
        users_rules: DesiredUsersRules = DesiredUsersRules(resource_naming=resource_naming)
        tree_check: DatabaseTreeCheck = self._database_tree_check(
            resource_naming=resource_naming, repositories=repositories
        )
        site_planner: SingleSitePermissionsPlanner = SingleSitePermissionsPlanner(
            resource_naming=resource_naming,
            creation_steps=creation_steps,
            permissions_steps=self._permissions_steps(repositories=repositories),
            deletion_planner=self._single_site_deletion_planner(
                resource_naming=resource_naming, repositories=repositories
            ),
        )
        single_site: SingleSitePermissionsUpdate = SingleSitePermissionsUpdate(
            clusters=self._clusters,
            users_rules=users_rules,
            tree_check=tree_check,
            name_availability=name_availability,
            resource_naming=resource_naming,
            planner=site_planner,
        )
        active_active: ActiveActivePermissionsUpdate = ActiveActivePermissionsUpdate(
            clusters=self._clusters,
            users_rules=users_rules,
            tree_check=CrdbTreeCheck(crdbs=crdbs, database_tree_check=tree_check),
            name_availability=name_availability,
            resource_naming=resource_naming,
            site_planner=site_planner,
            planner=ActiveActivePermissionsPlanner(
                site_planner=site_planner, active_active_steps=active_active_steps
            ),
        )
        self.database_permissions_update: SingleSiteDatabasePermissionsUpdate = self._command_starter_of(
            kind=single_site, operation_starter=operation_starter
        )
        self.crdb_permissions_update: ActiveActiveDatabasePermissionsUpdate = self._command_starter_of(
            kind=active_active, operation_starter=operation_starter
        )

    def _permissions_steps(self, *, repositories: ResourceRepositoryOpeners) -> PermissionsSteps:
        return PermissionsSteps(
            update_acl=UpdateAclStep(repositories=repositories.acl, update_waiter=self._action_waiter),
            read_permissions=ReadPermissionsStep(
                reader=PermissionReader(
                    users=repositories.user, roles=repositories.role, acls=repositories.acl
                )
            ),
            set_password=SetUserPasswordStep(
                repositories=repositories.user, update_waiter=self._action_waiter
            ),
        )

    def _database_tree_check(
        self, *, resource_naming: UserResourceNaming, repositories: ResourceRepositoryOpeners
    ) -> DatabaseTreeCheck:
        return DatabaseTreeCheck(
            databases=repositories.database,
            acls=repositories.acl,
            roles=repositories.role,
            users=repositories.user,
            resource_naming=resource_naming,
        )

    def _single_site_deletion_planner(
        self, *, resource_naming: UserResourceNaming, repositories: ResourceRepositoryOpeners
    ) -> SingleSiteDeletionPlanner:
        return SingleSiteDeletionPlanner(
            delete_database=DeleteDatabaseStep(
                repositories=repositories.database, deletion_waiter=self._database_waiter
            ),
            delete_user=DeleteResourceStep(
                repositories=repositories.user, completion_waiter=self._action_waiter
            ),
            delete_role=DeleteResourceStep(
                repositories=repositories.role, completion_waiter=self._action_waiter
            ),
            delete_acl=DeleteResourceStep(
                repositories=repositories.acl, completion_waiter=self._action_waiter
            ),
            resource_naming=resource_naming,
        )
