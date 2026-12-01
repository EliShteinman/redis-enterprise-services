import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.database_results import active_active_cluster_result, crdb_result
from redis_enterprise_services.commands.remaining_deletions import remaining_deletions
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiFields
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus, ResourceType
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.active_active_database_result import (
    ActiveActiveDatabaseResult,
)
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    reject_taken_names,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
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
from redis_enterprise_services.steps.crdb.read_crdb import CrdbConfigSnapshot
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
        target_resolver: ClusterTargetResolver,
        users_rules: DesiredUsersRules,
        tree_check: CrdbTreeCheck,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        site_planner: SingleSitePermissionsPlanner,
        planner: ActiveActivePermissionsPlanner,
        fields: ClusterApiFields,
        endpoints_field: str,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._target_resolver: ClusterTargetResolver = target_resolver
        self._users_rules: DesiredUsersRules = users_rules
        self._tree_check: CrdbTreeCheck = tree_check
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._site_planner: SingleSitePermissionsPlanner = site_planner
        self._planner: ActiveActivePermissionsPlanner = planner
        self._fields: ClusterApiFields = fields
        self._endpoints_field: str = endpoints_field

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
            added_names=list(dict.fromkeys(user.name for update in updates for user in update.diff.added)),
        )
        for update in updates:
            reject_added_users_without_a_password(diff=update.diff)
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
            targets=[
                self._target_resolver.target_for(address=address_of(cluster=cluster))
                for cluster in prepared.clusters
            ],
            kept_user_names={name for update in updates for name in update.diff.kept_user_names()},
        )
        reject_taken_names(
            taken=[
                taken
                for update in updates
                for taken in self._name_availability.find_taken_names(
                    clusters=[update.cluster],
                    requested_names=requested_user_names(
                        database_name=prepared.tree.name,
                        user_names=[user.name for user in update.diff.added],
                        resource_naming=self._resource_naming,
                    ),
                )
            ]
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
        self, *, prepared: PreparedCrdbPermissionsUpdate, record: SagaRecord, errors: ErrorSettings
    ) -> list[RemainingResource]:
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        updates: list[SiteUpdate] = prepared.site_updates()
        if stopped_in_the_irreversible_part(record=record):
            return changes_not_done(
                changes=[
                    change
                    for update in updates
                    for change in self._site_planner.password_changes(update=update)
                ],
                record=record,
                errors=errors,
            ) + remaining_deletions(
                planned_deletions=[
                    planned for update in updates for planned in self._site_planner.removals(update=update)
                ],
                record=record,
                errors=errors,
            )
        return changes_not_undone(
            changes=[
                *(
                    change
                    for update in updates
                    for change in self._site_planner.reversible_changes(update=update)
                ),
                *crdb_pairs_change(prepared=prepared, updates=updates),
            ],
            record=record,
            errors=errors,
        )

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
                "name": first[self._fields.name],
                "memory_size": first[self._fields.memory_size],
                "crdb": crdb_result(guid=str(prepared.tree.crdb_guid), crdb=crdb),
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
                            endpoints_field=self._endpoints_field,
                            key_of=update.key_of,
                        ),
                    )
                    for update in updates
                ],
            }
        )


def crdb_pairs_change(
    *, prepared: PreparedCrdbPermissionsUpdate, updates: list[SiteUpdate]
) -> list[PlannedChange]:
    if not any(update.diff.changes_the_pairs() for update in updates):
        return []
    return [
        PlannedChange(
            step_key=PERMISSIONS_STEP_KEY,
            cluster=prepared.coordinator(),
            resource_type=ResourceType.PERMISSIONS,
            name=prepared.tree.name,
            uid=None,
            crdb_guid=prepared.tree.crdb_guid,
        )
    ]


type ActiveActiveDatabasePermissionsUpdate = CommandStarter[
    UpdateCrdbPermissionsRequest, PreparedCrdbPermissionsUpdate
]
