import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import (
    active_active_cluster_result,
    active_active_result,
    database_read,
    site_cluster_result,
)
from redis_enterprise_services.commands.remaining_resources import remaining_not_done
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot, CrdbInstanceSettings
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveClusterResult,
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    TakenName,
    reject_taken_names,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.keys import (
    READ_CRDB_STEP_KEY,
)
from redis_enterprise_services.planning.placement import distinct_clusters_named
from redis_enterprise_services.planning.planned_resource import (
    PlannedDeletion,
    PlannedResource,
    planned_resources_of,
)
from redis_enterprise_services.planning.site import Sites
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
    site_updates,
)
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SiteUpdate,
)
from redis_enterprise_services.planning.update.users_diff import reject_added_users_without_a_password
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.permissions_update_result import (
    passwords_set_by_the_update,
    remaining_not_undone,
    stopped_in_the_irreversible_part,
    updated_permissions,
)
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCrdbPermissionsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    tree: CrdbTree
    users: list[DesiredUser]

    @property
    def site_updates(self) -> list[SiteUpdate]:
        return site_updates(sites=self.sites, tree=self.tree, users=self.users)


class ActiveActivePermissionsUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        users_rules: DesiredUsersRules,
        tree_check: CrdbTreeCheck,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        site_planner: SingleSitePermissionsPlanner,
        planner: ActiveActivePermissionsPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._users_rules: DesiredUsersRules = users_rules
        self._tree_check: CrdbTreeCheck = tree_check
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._site_planner: SingleSitePermissionsPlanner = site_planner
        self._planner: ActiveActivePermissionsPlanner = planner

    def prepare(self, *, request: UpdateCrdbPermissionsRequest) -> PreparedCrdbPermissionsUpdate:
        clusters: list[ConfiguredCluster] = distinct_clusters_named(
            clusters=self._clusters, fqdns=[site.cluster for site in request.crdb.sites]
        )
        prepared: PreparedCrdbPermissionsUpdate = PreparedCrdbPermissionsUpdate(
            sites=Sites.of_crdb(clusters=clusters), tree=request.crdb, users=request.users
        )
        updates: list[SiteUpdate] = prepared.site_updates
        self._users_rules.ensure_valid(
            database_name=request.crdb.name,
            users=request.users,
            added_names=added_user_names(updates=updates),
        )
        reject_sites_adding_users_without_a_password(updates=updates)
        logger.info(
            msg=f"updating the permissions of Active-Active {request.crdb.name} on "
            f"{[cluster.fqdn for cluster in clusters]} is prepared"
        )
        return prepared

    def task_name(self, *, prepared: PreparedCrdbPermissionsUpdate) -> str:
        return f"updating the permissions of Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedCrdbPermissionsUpdate) -> SagaPlan:
        return self._planner.plan(
            saga_id=trace_id, sites=prepared.sites, tree=prepared.tree, users=prepared.users
        )

    def check_before_start(self, *, prepared: PreparedCrdbPermissionsUpdate) -> None:
        updates: list[SiteUpdate] = prepared.site_updates
        self._tree_check.ensure_exactly_the_tree(
            tree=prepared.tree,
            addresses=prepared.sites.addresses,
        )
        reject_taken_names(taken=self._taken_names(database_name=prepared.tree.name, updates=updates))

    def _taken_names(self, *, database_name: str, updates: list[SiteUpdate]) -> list[TakenName]:
        return [
            taken
            for update in updates
            for taken in self._taken_names_on_site(database_name=database_name, update=update)
        ]

    def _taken_names_on_site(self, *, database_name: str, update: SiteUpdate) -> list[TakenName]:
        return self._name_availability.find_taken_names(
            clusters=[update.site.cluster],
            names=requested_user_names(
                database_name=database_name,
                user_names=[user.name for user in update.diff.added],
                resource_naming=self._resource_naming,
            ),
        )

    def fallback_cluster_url(self, *, prepared: PreparedCrdbPermissionsUpdate) -> str:
        return prepared.sites.coordinator.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=self._database_result(prepared=prepared, record=record),
        )

    def database_after_failure(
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> ActiveActiveDatabaseResult | None:
        if record.status is SagaStatus.ROLLED_BACK or not stopped_in_the_irreversible_part(record=record):
            return None
        return self._database_result(prepared=prepared, record=record)

    def remaining_resources(
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        if stopped_in_the_irreversible_part(record=record):
            return self._changes_not_done(updates=prepared.site_updates, record=record)
        return self._changes_not_undone(prepared=prepared, record=record)

    def _changes_not_done(self, *, updates: list[SiteUpdate], record: SagaRecord) -> list[RemainingResource]:
        return remaining_not_done(
            planned=[
                *self._password_changes(updates=updates),
                *planned_resources_of(deletions=self._removals(updates=updates)),
            ],
            record=record,
        )

    def _changes_not_undone(
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> list[RemainingResource]:
        updates: list[SiteUpdate] = prepared.site_updates
        return remaining_not_undone(
            changes=[
                *self._reversible_changes(updates=updates),
                *self._planner.role_permissions_change(
                    sites=prepared.sites, tree=prepared.tree, updates=updates
                ),
            ],
            new_acl_rules=self._new_acl_rules(updates=updates),
            record=record,
        )

    def _password_changes(self, *, updates: list[SiteUpdate]) -> list[PlannedResource]:
        return [change for update in updates for change in self._site_planner.password_changes(update=update)]

    def _removals(self, *, updates: list[SiteUpdate]) -> list[PlannedDeletion]:
        return [planned for update in updates for planned in self._site_planner.removals(update=update)]

    def _new_acl_rules(self, *, updates: list[SiteUpdate]) -> dict[str, str]:
        return {
            key: rule
            for update in updates
            for key, rule in self._site_planner.new_acl_rules(update=update).items()
        }

    def _reversible_changes(self, *, updates: list[SiteUpdate]) -> list[PlannedResource]:
        return [
            change for update in updates for change in self._site_planner.reversible_changes(update=update)
        ]

    def cluster_of_step(self, *, prepared: PreparedCrdbPermissionsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.sites.cluster_of_step(step_key=step_key)

    def _database_result(
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> ActiveActiveDatabaseResult:
        crdb: CrdbConfigSnapshot = record.result_of(key=READ_CRDB_STEP_KEY, result_type=CrdbConfigSnapshot)
        updates: list[SiteUpdate] = prepared.site_updates
        return active_active_result(
            guid=prepared.tree.crdb_guid,
            crdb=crdb,
            first_database_fields=database_read(record=record, keys=updates[0].site.keys),
            clusters=[
                self._updated_cluster_result(
                    update=update, instances=crdb.instances, users=prepared.users, record=record
                )
                for update in updates
            ],
        )

    def _updated_cluster_result(
        self,
        *,
        update: SiteUpdate,
        instances: list[CrdbInstanceSettings],
        users: list[DesiredUser],
        record: SagaRecord,
    ) -> ActiveActiveClusterResult:
        passwords_set: dict[str, str] = passwords_set_by_the_update(
            users=users,
            added_names={user.name for user in update.diff.added},
            password_changes=self._site_planner.password_changes(update=update),
            record=record,
        )
        return active_active_cluster_result(
            cluster=update.site.cluster,
            instances=instances,
            cluster_result=site_cluster_result(
                cluster=update.site.cluster,
                database_fields=database_read(record=record, keys=update.site.keys),
                permissions=updated_permissions(
                    record=record, users=users, passwords_set=passwords_set, keys=update.site.keys
                ),
            ),
        )


type ActiveActiveDatabasePermissionsUpdate = CommandStarter[
    UpdateCrdbPermissionsRequest, PreparedCrdbPermissionsUpdate
]


def added_user_names(*, updates: list[SiteUpdate]) -> list[str]:
    return list(dict.fromkeys(user.name for update in updates for user in update.diff.added))


def reject_sites_adding_users_without_a_password(*, updates: list[SiteUpdate]) -> None:
    for update in updates:
        reject_added_users_without_a_password(diff=update.diff)
