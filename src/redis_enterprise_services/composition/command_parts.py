from redis_enterprise_services.composition.cluster_access_wiring import ClusterAccessWiring
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.composition.resource_repository_openers import ResourceRepositoryOpeners
from redis_enterprise_services.config.defaults.request_limits_settings import RequestLimitsSettings
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings, DatabaseSettings
from redis_enterprise_services.crdbs.crdb_deleter import CrdbDeleter
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks
from redis_enterprise_services.databases.database_fields_repository_opener import (
    DatabaseFieldsRepositoryOpener,
)
from redis_enterprise_services.databases.polling_database_waiter import PollingDatabaseWaiter
from redis_enterprise_services.databases.supported_versions_reader import SupportedVersionsReader
from redis_enterprise_services.dtos.cluster.cluster_objects import NamedResource
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    name_listers_counting_crdb_names,
)
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.permissions.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.action_completion_waiter import ActionCompletionWaiter
from redis_enterprise_services.resources.models import NamedSpec
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.steps.crdb.create_crdb import CreateCrdbStep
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


class CommandParts:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        access: ClusterAccessWiring,
        database_settings: DatabaseSettings,
        crdb_task_settings: CrdbTaskSettings,
    ) -> None:
        self.clusters: list[ConfiguredCluster] = clusters
        self.request_limits: RequestLimitsSettings = RequestLimitsSettings.load()
        self._access: ClusterAccessWiring = access
        self._user_resources: UserResourcesSettings = UserResourcesSettings.load()
        self.resource_naming: UserResourceNaming = UserResourceNaming(settings=self._user_resources)
        resource_kinds: ResourceKinds = ResourceKinds(default_tags=database_settings.default_tags)
        self.repositories: ResourceRepositoryOpeners = ResourceRepositoryOpeners(
            connections=access.connections, kinds=resource_kinds
        )
        self.crdbs: CrdbRepositoryOpener = CrdbRepositoryOpener(
            connections=access.connections,
            database_body_builder=resource_kinds.database_body_builder,
            task_settings=crdb_task_settings,
        )
        self.crdb_deleter: CrdbDeleter = CrdbDeleter(crdbs=self.crdbs, crdb_tasks=access.crdb_tasks)
        self.name_availability: NameAvailability = NameAvailability(
            list_names_by_kind=name_listers_counting_crdb_names(
                repositories=self.repositories.by_cluster_resource_kind, crdbs=self.crdbs
            ),
        )
        self.creation_steps: CreationSteps = self._creation_steps()
        self.active_active_steps: ActiveActiveSteps = self._active_active_steps(resource_kinds=resource_kinds)
        self.database_tree_check: DatabaseTreeCheck = self._database_tree_check()
        self.crdb_tree_check: CrdbTreeCheck = CrdbTreeCheck(
            crdbs=self.crdbs, database_tree_check=self.database_tree_check
        )
        self.single_site_deletion_planner: SingleSiteDeletionPlanner = self._single_site_deletion_planner()
        self.permissions_steps: PermissionsSteps = self._permissions_steps()

    @property
    def action_waiter(self) -> ActionCompletionWaiter:
        return self._access.action_waiter

    @property
    def database_fields(self) -> DatabaseFieldsRepositoryOpener:
        return self._access.database_fields

    @property
    def database_waiter(self) -> PollingDatabaseWaiter:
        return self._access.database_waiter

    @property
    def database_upgrade_waiter(self) -> ActionCompletionWaiter:
        return self._access.database_upgrade_waiter

    @property
    def supported_versions(self) -> SupportedVersionsReader:
        return self._access.supported_versions

    @property
    def crdb_tasks(self) -> CrdbTasks:
        return self._access.crdb_tasks

    def _permissions_steps(self) -> PermissionsSteps:
        return PermissionsSteps(
            update_acl=UpdateAclStep(repositories=self.repositories.acl, update_waiter=self.action_waiter),
            read_permissions=ReadPermissionsStep(
                reader=PermissionReader(
                    users=self.repositories.user, roles=self.repositories.role, acls=self.repositories.acl
                )
            ),
            set_password=SetUserPasswordStep(
                repositories=self.repositories.user, update_waiter=self.action_waiter
            ),
        )

    def _create_user_resource_step[TSpec: NamedSpec, TStored: NamedResource](
        self, *, repositories: ResourceRepositoryOpener[TSpec, TStored]
    ) -> CreateResourceStep[TSpec]:
        return CreateResourceStep(repositories=repositories, completion_waiter=self.action_waiter)

    def _creation_steps(self) -> CreationSteps:
        return CreationSteps(
            create_database=CreateResourceStep(
                repositories=self.repositories.database, completion_waiter=self._access.database_waiter
            ),
            create_acl=self._create_user_resource_step(repositories=self.repositories.acl),
            create_role=self._create_user_resource_step(repositories=self.repositories.role),
            create_user=self._create_user_resource_step(repositories=self.repositories.user),
            update_database=UpdateDatabaseStep(
                repositories=self._access.database_fields, activation_waiter=self._access.database_waiter
            ),
            read_database=ReadDatabaseStep(repositories=self._access.database_fields),
            role_management=self._user_resources.role_management,
        )

    def _active_active_steps(self, *, resource_kinds: ResourceKinds) -> ActiveActiveSteps:
        return ActiveActiveSteps(
            create_crdb=CreateCrdbStep(
                crdbs=self.crdbs, crdb_tasks=self._access.crdb_tasks, crdb_deleter=self.crdb_deleter
            ),
            find_local_instance=FindLocalCrdbInstanceStep(
                crdbs=self.crdbs, activation_waiter=self._access.database_waiter
            ),
            update_instances=UpdateCrdbInstancesStep(crdbs=self.crdbs, crdb_tasks=self._access.crdb_tasks),
            read_crdb=ReadCrdbStep(crdbs=self.crdbs),
            database_body_builder=resource_kinds.database_body_builder,
        )

    def _database_tree_check(self) -> DatabaseTreeCheck:
        return DatabaseTreeCheck(
            databases=self.repositories.database,
            acls=self.repositories.acl,
            roles=self.repositories.role,
            users=self.repositories.user,
            resource_naming=self.resource_naming,
        )

    def _single_site_deletion_planner(self) -> SingleSiteDeletionPlanner:
        return SingleSiteDeletionPlanner(
            delete_database=DeleteDatabaseStep(
                repositories=self.repositories.database, deletion_waiter=self._access.database_waiter
            ),
            delete_user=DeleteResourceStep(
                repositories=self.repositories.user, completion_waiter=self.action_waiter
            ),
            delete_role=DeleteResourceStep(
                repositories=self.repositories.role, completion_waiter=self.action_waiter
            ),
            delete_acl=DeleteResourceStep(
                repositories=self.repositories.acl, completion_waiter=self.action_waiter
            ),
            resource_naming=self.resource_naming,
        )
