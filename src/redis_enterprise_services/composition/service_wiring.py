import time

import requests
from redis import Redis

from redis_enterprise_services.background.periodic_thread import PeriodicThread
from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.edge_cluster_api_caller import EdgeClusterApiCaller
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.cluster.waiting.read_again_polling import ReadAgainPolling
from redis_enterprise_services.cluster.waiting.status_polling import StatusPolling
from redis_enterprise_services.commands.command_execution import CommandExecution
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.outcome_translator import OutcomeTranslator
from redis_enterprise_services.config.redis_names_settings import NameLimit
from redis_enterprise_services.config.service_config import ServiceConfig
from redis_enterprise_services.crdbs.crdb_deletion import CrdbDeletion
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.creation.active_active_creation import (
    ActiveActiveCreation,
    PreparedActiveActiveCreation,
)
from redis_enterprise_services.creation.requests.create_crdb_request import CreateCrdbRequest
from redis_enterprise_services.creation.requests.create_database_request import CreateDatabaseRequest
from redis_enterprise_services.creation.single_site_creation import PreparedCreation, SingleSiteCreation
from redis_enterprise_services.databases.creation_body import DatabaseCreationBodyBuilder
from redis_enterprise_services.databases.new_database import NewDatabase
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.databases.rest_database_fields_repository import RestDatabaseFieldsRepository
from redis_enterprise_services.deletion.active_active_deletion import (
    ActiveActiveDeletion,
    PreparedCrdbDeletion,
)
from redis_enterprise_services.deletion.requests.delete_crdb_request import DeleteCrdbRequest
from redis_enterprise_services.deletion.requests.delete_database_request import DeleteDatabaseRequest
from redis_enterprise_services.deletion.single_site_deletion import PreparedDeletion, SingleSiteDeletion
from redis_enterprise_services.edge.client import EdgeClient, session_without_cookies
from redis_enterprise_services.enums.operation import ResourceType
from redis_enterprise_services.liveness.in_process_operation_heartbeats import InProcessOperationHeartbeats
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.planning.active_active_creation_planner import ActiveActiveCreationPlanner
from redis_enterprise_services.planning.active_active_deletion_planner import ActiveActiveDeletionPlanner
from redis_enterprise_services.planning.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.creation_steps import CreationSteps
from redis_enterprise_services.planning.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.name_availability import (
    NameAvailability,
    names_listed_by,
    names_of_all,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.request_rules import SpecRules
from redis_enterprise_services.planning.single_site_creation_planner import SingleSiteCreationPlanner
from redis_enterprise_services.planning.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.spec.database_defaults_validation import (
    reject_invalid_defaults_on_any_cluster,
)
from redis_enterprise_services.recovery.abandoned_sweep import AbandonedSweep
from redis_enterprise_services.resources.action_completion_waiter import ActionCompletionWaiter
from redis_enterprise_services.resources.creation_body_builder import (
    role_creation_body_builder,
    spec_creation_body,
)
from redis_enterprise_services.resources.models import NamedSpec, NewAcl, NewRole, NewUser
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.engine.compensator import Compensator
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.engine.step_runner import StepRunner
from redis_enterprise_services.state.redis_abandoned_store import RedisAbandonedStore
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
from redis_enterprise_services.steps.failure_classifier import ClusterFailureClassifier
from redis_enterprise_services.steps.read_database import ReadDatabaseStep
from redis_enterprise_services.steps.update_database import UpdateDatabaseStep
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling
from redis_enterprise_services.timing.sleep import sleep_for

OPERATION_HEARTBEAT_THREAD_NAME: str = "operation heartbeat"
ABANDONED_SWEEP_THREAD_NAME: str = "abandoned operations sweep"


class ServiceWiring:
    def __init__(self, *, config: ServiceConfig) -> None:
        self.config: ServiceConfig = config
        self._deadline_polling: DeadlinePolling = DeadlinePolling(monotonic=time.monotonic, sleep=sleep_for)
        self._wire_state()
        self._wire_background()
        self._wire_cluster_access()
        self._wire_database_creation()

    def start(self) -> None:
        self._heartbeat_thread.start()
        self._abandoned_sweep_thread.start()

    def stop(self) -> None:
        self._abandoned_sweep_thread.stop()
        self._task_runner.close()
        self._heartbeat_thread.stop()
        self._edge_session.close()
        self._redis_client.close()

    def _wire_state(self) -> None:
        self._redis_client: Redis = build_redis_client(settings=self.config.state)
        classifier: ClusterFailureClassifier = ClusterFailureClassifier(cluster_api=self.config.cluster_api)
        keys: RedisKeys = RedisKeys(key_prefix=self.config.state.key_prefix, templates=self.config.state.keys)
        self.operation_store: RedisOperationStore = RedisOperationStore(
            client=self._redis_client,
            keys=keys,
            finished_ttl=self.config.state.finished_ttl,
            heartbeat_ttl=self.config.liveness.heartbeat_ttl,
        )
        self._heartbeat_store: RedisHeartbeatStore = RedisHeartbeatStore(
            client=self._redis_client, keys=keys, heartbeat_ttl=self.config.liveness.heartbeat_ttl
        )
        self._saga_executor: SagaExecutor = SagaExecutor(
            record_writer=RedisSagaRecordStore(
                client=self._redis_client, keys=keys, finished_ttl=self.config.state.finished_ttl
            ),
            lock=RedisSagaLock(
                client=self._redis_client,
                keys=keys,
                settings=self.config.state.lock,
                deadline_polling=self._deadline_polling,
            ),
            runner=StepRunner(
                settings=self.config.saga,
                classifier=classifier,
                sleep=sleep_for,
            ),
            compensator=Compensator(
                settings=self.config.saga,
                classifier=classifier,
                sleep=sleep_for,
            ),
        )
        self._abandoned_store: RedisAbandonedStore = RedisAbandonedStore(
            client=self._redis_client, keys=keys, finished_ttl=self.config.state.finished_ttl
        )

    def _wire_background(self) -> None:
        self._task_runner: ThreadPoolTaskRunner = ThreadPoolTaskRunner(settings=self.config.background)
        self._operation_heartbeats: InProcessOperationHeartbeats = InProcessOperationHeartbeats(
            heartbeat_store=self._heartbeat_store
        )
        self._heartbeat_thread: PeriodicThread = PeriodicThread(
            name=OPERATION_HEARTBEAT_THREAD_NAME,
            interval=self.config.liveness.heartbeat_interval,
            task=self._operation_heartbeats.mark_tracked_alive,
        )
        self._abandoned_sweep_thread: PeriodicThread = PeriodicThread(
            name=ABANDONED_SWEEP_THREAD_NAME,
            interval=self.config.liveness.abandoned_sweep_interval,
            task=AbandonedSweep(store=self._abandoned_store, errors=self.config.errors).sweep,
        )

    def _wire_cluster_access(self) -> None:
        self._edge_session: requests.Session = session_without_cookies()
        self._cluster_api_caller: EdgeClusterApiCaller = EdgeClusterApiCaller(
            edge_client=EdgeClient(settings=self.config.edge, session=self._edge_session),
            cluster_api=self.config.cluster_api,
        )
        self._target_resolver: ClusterTargetResolver = ClusterTargetResolver(
            credentials_by_api_url={cluster.api_url: cluster.credentials for cluster in self.config.clusters}
        )
        read_again_polling: ReadAgainPolling = ReadAgainPolling(
            deadline_polling=self._deadline_polling, cluster_api=self.config.cluster_api
        )
        status_polling: StatusPolling = StatusPolling(
            read_again_polling=read_again_polling, cluster_api=self.config.cluster_api
        )
        self._database_fields: RestDatabaseFieldsRepository = RestDatabaseFieldsRepository(
            cluster_api_caller=self._cluster_api_caller, settings=self.config.database
        )
        self._database_waiter: PollingDatabaseWaiter = PollingDatabaseWaiter(
            fields_reader=self._database_fields,
            read_again_polling=read_again_polling,
            status_polling=status_polling,
            settings=self.config.database,
        )
        self._crdb_tasks: CrdbTasks = CrdbTasks(
            cluster_api_caller=self._cluster_api_caller,
            status_polling=status_polling,
            settings=self.config.crdb.task,
            cluster_api=self.config.cluster_api,
            errors=self.config.errors,
        )
        self._action_waiter: ActionCompletionWaiter = ActionCompletionWaiter(
            action_waiter=PollingActionWaiter(
                cluster_api_caller=self._cluster_api_caller,
                status_polling=status_polling,
                settings=self.config.action,
            )
        )

    def _wire_database_creation(self) -> None:
        resource_naming: UserResourceNaming = UserResourceNaming(settings=self.config.user_resources)
        database_body_builder: DatabaseCreationBodyBuilder = DatabaseCreationBodyBuilder(
            default_user_password_by_api_url={
                cluster.api_url: cluster.default_user_password for cluster in self.config.clusters
            },
            default_tags=self.config.database.default_tags,
        )
        databases: RestResourceRepository[NewDatabase] = RestResourceRepository(
            cluster_api_caller=self._cluster_api_caller,
            cluster_api=self.config.cluster_api,
            api=self.config.database,
            build_body=database_body_builder,
        )
        acls: RestResourceRepository[NewAcl] = RestResourceRepository(
            cluster_api_caller=self._cluster_api_caller,
            cluster_api=self.config.cluster_api,
            api=self.config.acl,
            build_body=spec_creation_body,
        )
        roles: RestResourceRepository[NewRole] = RestResourceRepository(
            cluster_api_caller=self._cluster_api_caller,
            cluster_api=self.config.cluster_api,
            api=self.config.role,
            build_body=role_creation_body_builder(role=self.config.role),
        )
        users: RestResourceRepository[NewUser] = RestResourceRepository(
            cluster_api_caller=self._cluster_api_caller,
            cluster_api=self.config.cluster_api,
            api=self.config.user,
            build_body=spec_creation_body,
        )
        crdbs: RestCrdbRepository = RestCrdbRepository(
            cluster_api_caller=self._cluster_api_caller,
            database_body_builder=database_body_builder,
            settings=self.config.crdb,
        )
        reject_invalid_defaults_on_any_cluster(
            settings=self.config.database_defaults, clusters=self.config.clusters
        )
        database_defaults: DatabaseDefaults = DatabaseDefaults(settings=self.config.database_defaults)
        database_name_limit: NameLimit = NameLimit(
            pattern=self.config.redis_names.database.pattern,
            max_length=self.config.naming.database.max_length,
        )
        spec_rules: SpecRules = SpecRules(
            database_name_limit=database_name_limit,
            resource_naming=resource_naming,
            redis_names=self.config.redis_names,
            redis_rules=self.config.redis_rules,
        )
        name_availability: NameAvailability = NameAvailability(
            list_names_by_kind={
                ResourceType.DATABASE: names_of_all(
                    names_listed_by(repository=databases), crdbs.list_crdb_names
                ),
                ResourceType.ACL: names_listed_by(repository=acls),
                ResourceType.ROLE: names_listed_by(repository=roles),
                ResourceType.USER: names_listed_by(repository=users),
            },
            target_resolver=self._target_resolver,
        )
        steps: CreationSteps = CreationSteps(
            create_database=CreateResourceStep(
                repository=databases,
                completion_waiter=self._database_waiter,
                target_resolver=self._target_resolver,
            ),
            create_acl=CreateResourceStep(
                repository=acls, completion_waiter=self._action_waiter, target_resolver=self._target_resolver
            ),
            create_role=CreateResourceStep(
                repository=roles, completion_waiter=self._action_waiter, target_resolver=self._target_resolver
            ),
            create_user=CreateResourceStep(
                repository=users, completion_waiter=self._action_waiter, target_resolver=self._target_resolver
            ),
            update_database=UpdateDatabaseStep(
                repository=self._database_fields,
                activation_waiter=self._database_waiter,
                target_resolver=self._target_resolver,
                settings=self.config.database,
            ),
            read_database=ReadDatabaseStep(
                fields_reader=self._database_fields,
                target_resolver=self._target_resolver,
                settings=self.config.database,
            ),
            role_management=self.config.user_resources.role_management,
            roles_permissions_field=self.config.cluster_api.fields.roles_permissions,
        )
        active_active_steps: ActiveActiveSteps = ActiveActiveSteps(
            create_crdb=CreateCrdbStep(
                repository=crdbs,
                crdb_tasks=self._crdb_tasks,
                crdb_deletion=CrdbDeletion(repository=crdbs, crdb_tasks=self._crdb_tasks),
                target_resolver=self._target_resolver,
                settings=self.config.crdb.task,
            ),
            find_local_instance=FindLocalCrdbInstanceStep(
                repository=crdbs,
                activation_waiter=self._database_waiter,
                target_resolver=self._target_resolver,
            ),
            update_instances=UpdateCrdbInstancesStep(
                repository=crdbs,
                crdb_tasks=self._crdb_tasks,
                target_resolver=self._target_resolver,
                database=self.config.database,
            ),
            read_crdb=ReadCrdbStep(
                repository=crdbs,
                target_resolver=self._target_resolver,
                database=self.config.database,
                crdb=self.config.crdb,
            ),
            database_body_builder=database_body_builder,
            database_secret_fields=self.config.database.secret_fields,
            roles_permissions_field=self.config.cluster_api.fields.roles_permissions,
        )
        operation_starter: OperationStarter = OperationStarter(
            store=self.operation_store,
            task_runner=self._task_runner,
            operation_heartbeats=self._operation_heartbeats,
            errors=self.config.errors,
        )
        single_site: SingleSiteCreation = SingleSiteCreation(
            spec_rules=spec_rules,
            cluster_api=self.config.cluster_api,
            database=self.config.database,
            resource_naming=resource_naming,
            clusters=self.config.clusters,
            database_defaults=database_defaults,
            name_availability=name_availability,
            planner=SingleSiteCreationPlanner(
                resource_naming=resource_naming, steps=steps, lock_key_templates=self.config.state.lock_keys
            ),
        )
        active_active: ActiveActiveCreation = ActiveActiveCreation(
            spec_rules=spec_rules,
            cluster_api=self.config.cluster_api,
            database=self.config.database,
            resource_naming=resource_naming,
            clusters=self.config.clusters,
            database_defaults=database_defaults,
            name_availability=name_availability,
            planner=ActiveActiveCreationPlanner(
                resource_naming=resource_naming,
                database_defaults=database_defaults,
                steps=steps,
                active_active_steps=active_active_steps,
                lock_key_templates=self.config.state.lock_keys,
            ),
        )
        self.database_creation: CommandStarter[CreateDatabaseRequest, PreparedCreation] = CommandStarter(
            kind=single_site,
            execution=CommandExecution(
                kind=single_site,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=single_site, errors=self.config.errors),
                operation_store=self.operation_store,
                errors=self.config.errors,
            ),
            operation_starter=operation_starter,
        )
        self.crdb_creation: CommandStarter[CreateCrdbRequest, PreparedActiveActiveCreation] = CommandStarter(
            kind=active_active,
            execution=CommandExecution(
                kind=active_active,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=active_active, errors=self.config.errors),
                operation_store=self.operation_store,
                errors=self.config.errors,
            ),
            operation_starter=operation_starter,
        )
        self._wire_database_deletion(
            resource_naming=resource_naming,
            operation_starter=operation_starter,
            crdbs=crdbs,
            databases=databases,
            acls=acls,
            roles=roles,
            users=users,
        )

    def _wire_database_deletion(
        self,
        *,
        resource_naming: UserResourceNaming,
        operation_starter: OperationStarter,
        crdbs: RestCrdbRepository,
        databases: RestResourceRepository[NewDatabase],
        acls: RestResourceRepository[NewAcl],
        roles: RestResourceRepository[NewRole],
        users: RestResourceRepository[NewUser],
    ) -> None:
        tree_check: DatabaseTreeCheck = DatabaseTreeCheck(
            databases=databases,
            acls=acls,
            roles=roles,
            users=users,
            resource_naming=resource_naming,
            fields=self.config.cluster_api.fields,
            role=self.config.role,
        )
        site_planner: SingleSiteDeletionPlanner = SingleSiteDeletionPlanner(
            delete_database=DeleteDatabaseStep(
                repository=databases,
                deletion_waiter=self._database_waiter,
                target_resolver=self._target_resolver,
                settings=self.config.database,
                status_field=self.config.cluster_api.fields.status,
            ),
            delete_user=self._delete_step(repository=users),
            delete_role=self._delete_step(repository=roles),
            delete_acl=self._delete_step(repository=acls),
            resource_naming=resource_naming,
            lock_key_templates=self.config.state.lock_keys,
        )
        single_site: SingleSiteDeletion = SingleSiteDeletion(
            clusters=self.config.clusters,
            target_resolver=self._target_resolver,
            tree_check=tree_check,
            planner=site_planner,
        )
        active_active: ActiveActiveDeletion = ActiveActiveDeletion(
            clusters=self.config.clusters,
            target_resolver=self._target_resolver,
            tree_check=CrdbTreeCheck(crdbs=crdbs, database_tree_check=tree_check),
            planner=ActiveActiveDeletionPlanner(
                delete_crdb=DeleteCrdbStep(
                    crdb_deletion=CrdbDeletion(repository=crdbs, crdb_tasks=self._crdb_tasks),
                    databases=databases,
                    target_resolver=self._target_resolver,
                ),
                site_planner=site_planner,
                lock_key_templates=self.config.state.lock_keys,
            ),
        )
        self.database_deletion: CommandStarter[DeleteDatabaseRequest, PreparedDeletion] = CommandStarter(
            kind=single_site,
            execution=CommandExecution(
                kind=single_site,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=single_site, errors=self.config.errors),
                operation_store=self.operation_store,
                errors=self.config.errors,
            ),
            operation_starter=operation_starter,
        )

        self.crdb_deletion: CommandStarter[DeleteCrdbRequest, PreparedCrdbDeletion] = CommandStarter(
            kind=active_active,
            execution=CommandExecution(
                kind=active_active,
                saga_executor=self._saga_executor,
                outcome_translator=OutcomeTranslator(kind=active_active, errors=self.config.errors),
                operation_store=self.operation_store,
                errors=self.config.errors,
            ),
            operation_starter=operation_starter,
        )

    def _delete_step[TSpec: NamedSpec](
        self, *, repository: RestResourceRepository[TSpec]
    ) -> DeleteResourceStep[TSpec]:
        return DeleteResourceStep(
            repository=repository,
            completion_waiter=self._action_waiter,
            target_resolver=self._target_resolver,
        )
