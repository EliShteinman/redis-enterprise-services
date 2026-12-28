import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import database_read, database_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.placement import cluster_named
from redis_enterprise_services.planning.planned_resource import planned_resources_of
from redis_enterprise_services.planning.site import Site
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.permissions.permissions_changes import (
    new_acl_rules,
    password_changes,
    reversible_changes,
    role_permissions_change,
)
from redis_enterprise_services.planning.update.permissions.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
)
from redis_enterprise_services.planning.update.permissions.site_update import SiteUpdate, site_update
from redis_enterprise_services.planning.update.permissions.users_diff import (
    UsersDiff,
    reject_added_users_without_a_password,
    users_diff,
)
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.permissions_update_result import (
    passwords_set_by_the_update,
    remaining_not_undone,
    stopped_in_the_irreversible_part,
    updated_permissions,
)
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedPermissionsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    site: Site
    tree: DatabaseTree
    users: list[DesiredUser]

    @property
    def update(self) -> SiteUpdate:
        return site_update(site=self.site, tree=self.tree, users=self.users)


class SingleSitePermissionsUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        users_rules: DesiredUsersRules,
        tree_check: DatabaseTreeCheck,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        planner: SingleSitePermissionsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._users_rules: DesiredUsersRules = users_rules
        self._tree_check: DatabaseTreeCheck = tree_check
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._planner: SingleSitePermissionsPlanner = planner

    def prepare(self, *, request: UpdateDatabasePermissionsRequest) -> PreparedPermissionsUpdate:
        cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.target.cluster)
        diff: UsersDiff = users_diff(held=request.database.permissions, desired=request.users)
        self._users_rules.ensure_valid(
            database_name=request.database.name,
            users=request.users,
            added_names=[user.name for user in diff.added],
        )
        reject_added_users_without_a_password(diff=diff)
        logger.info(msg=f"updating the permissions of {request.database.name} on {cluster.fqdn} is prepared")
        return PreparedPermissionsUpdate(
            site=Site.alone(cluster=cluster), tree=request.database, users=request.users
        )

    def task_name(self, *, prepared: PreparedPermissionsUpdate) -> str:
        return f"updating the permissions of {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedPermissionsUpdate) -> SagaPlan:
        return self._planner.plan(site=prepared.site, tree=prepared.tree, users=prepared.users)

    def check_before_start(self, *, prepared: PreparedPermissionsUpdate) -> None:
        update: SiteUpdate = prepared.update
        self._tree_check.ensure_exactly_the_tree(
            address=prepared.site.address,
            tree=prepared.tree,
        )
        if update.diff.added:
            self._name_availability.ensure_free(
                clusters=[prepared.site.cluster],
                names=requested_user_names(
                    database_name=prepared.tree.name,
                    user_names=[user.name for user in update.diff.added],
                    resource_naming=self._resource_naming,
                ),
            )

    def fallback_cluster_url(self, *, prepared: PreparedPermissionsUpdate) -> str:
        return prepared.site.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedPermissionsUpdate, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._database_result(prepared=prepared, record=record),
        )

    def database_after_failure(
        self, *, prepared: PreparedPermissionsUpdate, record: SagaRecord
    ) -> DatabaseResult | None:
        if record.status is SagaStatus.ROLLED_BACK or not stopped_in_the_irreversible_part(record=record):
            return None
        return self._database_result(prepared=prepared, record=record)

    def remaining_resources(
        self, *, prepared: PreparedPermissionsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        if stopped_in_the_irreversible_part(record=record):
            return self._changes_not_done(update=prepared.update, record=record)
        return self._changes_not_undone(update=prepared.update, record=record)

    def cluster_of_step(self, *, prepared: PreparedPermissionsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.site.cluster

    def _changes_not_done(self, *, update: SiteUpdate, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_done(
            planned=[
                *password_changes(update=update),
                *planned_resources_of(deletions=self._planner.removals(update=update)),
            ],
            record=record,
        )

    def _changes_not_undone(self, *, update: SiteUpdate, record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_undone(
            changes=[
                *reversible_changes(update=update, resource_naming=self._resource_naming),
                *role_permissions_change(update=update),
            ],
            new_acl_rules=new_acl_rules(update=update),
            record=record,
        )

    def _database_result(self, *, prepared: PreparedPermissionsUpdate, record: SagaRecord) -> DatabaseResult:
        update: SiteUpdate = prepared.update
        passwords_set: dict[str, str] = passwords_set_by_the_update(
            users=prepared.users,
            added_names={user.name for user in update.diff.added},
            password_changes=password_changes(update=update),
            record=record,
        )
        return database_result(
            cluster=prepared.site.cluster,
            database_fields=database_read(record=record, keys=update.site.keys),
            permissions=updated_permissions(
                record=record, users=prepared.users, passwords_set=passwords_set, keys=update.site.keys
            ),
        )


type SingleSiteDatabasePermissionsUpdate = CommandStarter[
    UpdateDatabasePermissionsRequest, PreparedPermissionsUpdate
]
