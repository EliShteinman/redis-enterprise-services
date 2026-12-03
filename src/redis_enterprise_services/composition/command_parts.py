from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks
from redis_enterprise_services.composition.cluster_access_wiring import ClusterAccessWiring
from redis_enterprise_services.composition.resource_kinds import ResourceKinds
from redis_enterprise_services.config.defaults.database_defaults_settings import DatabaseDefaultsSettings
from redis_enterprise_services.config.defaults.user_resources_settings import UserResourcesSettings
from redis_enterprise_services.config.redis_api.redis_api_settings import CrdbTaskSettings, DatabaseSettings
from redis_enterprise_services.crdbs.crdb_deleter import CrdbDeleter
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.planning.creation.active_active_steps import ActiveActiveSteps
from redis_enterprise_services.planning.creation.creation_steps import CreationSteps
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    name_listers_counting_crdb_names,
)
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import SingleSiteDeletionPlanner
from redis_enterprise_services.planning.spec.database_defaults import DatabaseDefaults
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.permissions_steps import PermissionsSteps
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.resources.models import NamedSpec
from redis_enterprise_services.resources.permission_reader import PermissionReader
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener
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
        self._access: ClusterAccessWiring = access
        self._user_resources: UserResourcesSettings = UserResourcesSettings.load()
        self.resource_naming: UserResourceNaming = UserResourceNaming(settings=self._user_resources)
        self.resource_kinds: ResourceKinds = ResourceKinds(default_tags=database_settings.default_tags)
        self.crdbs: CrdbRepositories = CrdbRepositories(
            database_body_builder=self.resource_kinds.database.build_body, task_settings=crdb_task_settings
        )
        self.crdb_deleter: CrdbDeleter = CrdbDeleter(crdbs=self.crdbs, crdb_tasks=access.crdb_tasks)
        self.name_availability: NameAvailability = NameAvailability(
            list_names_by_kind=name_listers_counting_crdb_names(
                resource_kinds=self.resource_kinds.by_cluster_resource_kind(), crdbs=self.crdbs
            ),
            cluster_resources=access.cluster_resources,
        )
        self.creation_steps: CreationSteps = self._creation_steps()
        self.active_active_steps: ActiveActiveSteps = self._active_active_steps()
        self.database_tree_check: DatabaseTreeCheck = self._database_tree_check()
        self.crdb_tree_check: CrdbTreeCheck = CrdbTreeCheck(
            crdbs=self.crdbs,
            database_tree_check=self.database_tree_check,
            clusters=access.cluster_resources,
        )
        self.single_site_deletion_planner: SingleSiteDeletionPlanner = self._single_site_deletion_planner()
        self.permissions_steps: PermissionsSteps = self._permissions_steps()
        self.database_defaults: DatabaseDefaults = DatabaseDefaults(settings=DatabaseDefaultsSettings.load())

    @property
    def cluster_resources(self) -> ClusterResourcesOpener:
        return self._access.cluster_resources

    @property
    def crdb_tasks(self) -> CrdbTasks:
        return self._access.crdb_tasks

    def _permissions_steps(self) -> PermissionsSteps:
        return PermissionsSteps(
            update_acl=UpdateAclStep(
                resource_kind=self.resource_kinds.acl,
                action_waiter=self._access.polling_action_waiter,
                clusters=self.cluster_resources,
            ),
            read_permissions=ReadPermissionsStep(
                reader=PermissionReader(
                    users=self.resource_kinds.user,
                    roles=self.resource_kinds.role,
                    acls=self.resource_kinds.acl,
                ),
                clusters=self.cluster_resources,
            ),
            set_password=SetUserPasswordStep(
                resource_kind=self.resource_kinds.user,
                action_waiter=self._access.polling_action_waiter,
                clusters=self.cluster_resources,
            ),
        )

    def _creation_steps(self) -> CreationSteps:
        return CreationSteps(
            create_database=CreateResourceStep(
                resource_kind=self.resource_kinds.database,
                completion_waiter=self._access.database_waiter,
                clusters=self.cluster_resources,
            ),
            create_acl=self._create_step(resource_kind=self.resource_kinds.acl),
            create_role=self._create_step(resource_kind=self.resource_kinds.role),
            create_user=self._create_step(resource_kind=self.resource_kinds.user),
            update_database=UpdateDatabaseStep(
                clusters=self.cluster_resources, activation_waiter=self._access.database_waiter
            ),
            read_database=ReadDatabaseStep(clusters=self.cluster_resources),
            role_management=self._user_resources.role_management,
        )

    def _active_active_steps(self) -> ActiveActiveSteps:
        return ActiveActiveSteps(
            create_crdb=CreateCrdbStep(
                crdbs=self.crdbs,
                crdb_tasks=self._access.crdb_tasks,
                crdb_deleter=self.crdb_deleter,
                clusters=self.cluster_resources,
            ),
            find_local_instance=FindLocalCrdbInstanceStep(
                crdbs=self.crdbs,
                activation_waiter=self._access.database_waiter,
                clusters=self.cluster_resources,
            ),
            update_instances=UpdateCrdbInstancesStep(
                crdbs=self.crdbs, crdb_tasks=self._access.crdb_tasks, clusters=self.cluster_resources
            ),
            read_crdb=ReadCrdbStep(crdbs=self.crdbs, clusters=self.cluster_resources),
            database_body_builder=self.resource_kinds.database.build_body,
        )

    def _database_tree_check(self) -> DatabaseTreeCheck:
        return DatabaseTreeCheck(
            databases=self.resource_kinds.database,
            acls=self.resource_kinds.acl,
            roles=self.resource_kinds.role,
            users=self.resource_kinds.user,
            resource_naming=self.resource_naming,
            clusters=self.cluster_resources,
        )

    def _single_site_deletion_planner(self) -> SingleSiteDeletionPlanner:
        return SingleSiteDeletionPlanner(
            delete_database=DeleteDatabaseStep(
                resource_kind=self.resource_kinds.database,
                deletion_waiter=self._access.database_waiter,
                clusters=self.cluster_resources,
            ),
            delete_user=self._delete_step(resource_kind=self.resource_kinds.user),
            delete_role=self._delete_step(resource_kind=self.resource_kinds.role),
            delete_acl=self._delete_step(resource_kind=self.resource_kinds.acl),
            resource_naming=self.resource_naming,
        )

    def _create_step[TSpec: NamedSpec](
        self, *, resource_kind: ResourceKind[TSpec]
    ) -> CreateResourceStep[TSpec]:
        return CreateResourceStep(
            resource_kind=resource_kind,
            completion_waiter=self._access.action_waiter,
            clusters=self.cluster_resources,
        )

    def _delete_step[TSpec: NamedSpec](
        self, *, resource_kind: ResourceKind[TSpec]
    ) -> DeleteResourceStep[TSpec]:
        return DeleteResourceStep(
            resource_kind=resource_kind,
            completion_waiter=self._access.action_waiter,
            clusters=self.cluster_resources,
        )
