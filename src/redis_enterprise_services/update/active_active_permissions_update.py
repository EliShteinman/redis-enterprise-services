import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import active_active_cluster_result, crdb_result
from redis_enterprise_services.commands.remaining_deletions import remaining_deletions
from redis_enterprise_services.consts.cluster_api import MEMORY_SIZE_FIELD, NAME_FIELD
from redis_enterprise_services.dtos.steps.crdb_config_snapshot import CrdbConfigSnapshot
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    TakenName,
    reject_taken_names,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.deletion.single_site_deletion_planner import PlannedDeletion
from redis_enterprise_services.planning.keys import (
    PERMISSIONS_STEP_KEY,
    READ_CRDB_STEP_KEY,
    SITE_KEY_SEPARATOR,
)
from redis_enterprise_services.planning.placement import (
    address_of,
    cluster_named,
    coordinator_of,
    reject_a_cluster_named_by_two_sites,
)
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.active_active_permissions_planner import (
    ActiveActivePermissionsPlanner,
    PlacedSite,
    site_updates,
)
from redis_enterprise_services.planning.update.planned_change import PlannedChange
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SiteUpdate,
)
from redis_enterprise_services.planning.update.users_diff import reject_added_users_without_a_password
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.update.permissions_update_result import (
    changes_not_done,
    changes_not_undone,
    database_read,
    passwords_set_by_the_update,
    stopped_in_the_irreversible_part,
    updated_cluster_result,
)
from redis_enterprise_services.update.requests.update_crdb_permissions_request import (
    UpdateCrdbPermissionsRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedCrdbPermissionsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    clusters: list[ConfiguredCluster]
    tree: CrdbTree
    users: list[DesiredUser]

    def placed_sites(self) -> list[PlacedSite]:
        return list(zip(self.clusters, self.tree.sites, strict=True))

    def coordinator(self) -> ConfiguredCluster:
        return coordinator_of(clusters=self.clusters)

    def site_updates(self) -> list[SiteUpdate]:
        return site_updates(sites=self.placed_sites(), tree=self.tree, users=self.users)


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
        clusters: list[ConfiguredCluster] = [
            cluster_named(clusters=self._clusters, fqdn=site.cluster) for site in request.crdb.sites
        ]
        reject_a_cluster_named_by_two_sites(clusters=clusters)
        prepared: PreparedCrdbPermissionsUpdate = PreparedCrdbPermissionsUpdate(
            clusters=clusters, tree=request.crdb, users=request.users
        )
        updates: list[SiteUpdate] = prepared.site_updates()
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
            saga_id=trace_id, sites=prepared.placed_sites(), tree=prepared.tree, users=prepared.users
        )

    def check_before_start(self, *, prepared: PreparedCrdbPermissionsUpdate) -> None:
        updates: list[SiteUpdate] = prepared.site_updates()
        self._tree_check.ensure_the_whole_tree(
            tree=prepared.tree,
            addresses=[address_of(cluster=cluster) for cluster in prepared.clusters],
            kept_user_names=kept_user_names(updates=updates),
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
            clusters=[update.cluster],
            requested_names=requested_user_names(
                database_name=database_name,
                user_names=[user.name for user in update.diff.added],
                resource_naming=self._resource_naming,
            ),
        )

    def fallback_cluster_url(self, *, prepared: PreparedCrdbPermissionsUpdate) -> str:
        return prepared.coordinator().api_url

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
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        updates: list[SiteUpdate] = prepared.site_updates()
        if stopped_in_the_irreversible_part(record=record):
            return changes_not_done(
                changes=self._password_changes(updates=updates), record=record
            ) + remaining_deletions(planned_deletions=self._removals(updates=updates), record=record)
        return changes_not_undone(
            changes=[
                *self._reversible_changes(updates=updates),
                *crdb_role_permissions_change(prepared=prepared, updates=updates),
            ],
            record=record,
        )

    def _password_changes(self, *, updates: list[SiteUpdate]) -> list[PlannedChange]:
        return [change for update in updates for change in self._site_planner.password_changes(update=update)]

    def _removals(self, *, updates: list[SiteUpdate]) -> list[PlannedDeletion]:
        return [planned for update in updates for planned in self._site_planner.removals(update=update)]

    def _reversible_changes(self, *, updates: list[SiteUpdate]) -> list[PlannedChange]:
        return [
            change for update in updates for change in self._site_planner.reversible_changes(update=update)
        ]

    def cluster_of_step(self, *, prepared: PreparedCrdbPermissionsUpdate, step_key: str) -> ConfiguredCluster:
        for cluster in prepared.clusters:
            if step_key.startswith(f"{cluster.fqdn}{SITE_KEY_SEPARATOR}"):
                return cluster
        return prepared.coordinator()

    def _database_result(
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord
    ) -> ActiveActiveDatabaseResult:
        crdb: CrdbConfigSnapshot = CrdbConfigSnapshot.model_validate(
            obj=record.step(key=READ_CRDB_STEP_KEY).result
        )
        updates: list[SiteUpdate] = prepared.site_updates()
        first: dict[str, JsonValue] = database_read(record=record, key_of=updates[0].key_of)
        return ActiveActiveDatabaseResult.model_validate(
            obj={
                "kind": DatabaseKind.ACTIVE_ACTIVE,
                "name": first[NAME_FIELD],
                "memory_size": first[MEMORY_SIZE_FIELD],
                "crdb": crdb_result(guid=prepared.tree.crdb_guid, crdb=crdb),
                "clusters": [
                    active_active_cluster_result(
                        cluster=update.cluster,
                        instances=crdb.instances,
                        cluster_result=updated_cluster_result(
                            cluster=update.cluster,
                            record=record,
                            users=prepared.users,
                            passwords_set=passwords_set_by_the_update(
                                users=prepared.users,
                                added_names={user.name for user in update.diff.added},
                                password_changes=self._site_planner.password_changes(update=update),
                                record=record,
                            ),
                            key_of=update.key_of,
                        ),
                    )
                    for update in updates
                ],
            }
        )


def crdb_role_permissions_change(
    *, prepared: PreparedCrdbPermissionsUpdate, updates: list[SiteUpdate]
) -> list[PlannedChange]:
    if not any(update.diff.changes_the_role_permissions() for update in updates):
        return []
    return [
        PlannedChange(
            step_key=PERMISSIONS_STEP_KEY,
            cluster=prepared.coordinator(),
            resource_type=ClusterResourceKind.PERMISSIONS,
            name=prepared.tree.name,
            uid=None,
            crdb_guid=prepared.tree.crdb_guid,
        )
    ]


type ActiveActiveDatabasePermissionsUpdate = CommandStarter[
    UpdateCrdbPermissionsRequest, PreparedCrdbPermissionsUpdate
]


def added_user_names(*, updates: list[SiteUpdate]) -> list[str]:
    return list(dict.fromkeys(user.name for update in updates for user in update.diff.added))


def kept_user_names(*, updates: list[SiteUpdate]) -> set[str]:
    return {name for update in updates for name in update.diff.kept_user_names()}


def reject_sites_adding_users_without_a_password(*, updates: list[SiteUpdate]) -> None:
    for update in updates:
        reject_added_users_without_a_password(diff=update.diff)
