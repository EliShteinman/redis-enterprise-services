import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.remaining_deletions import remaining_deletions
from redis_enterprise_services.config.redis_api.redis_api_settings import ClusterApiFields
from redis_enterprise_services.config.service.error_settings import ErrorSettings
from redis_enterprise_services.enums.database import DatabaseKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.exceptions.planning import InvalidRequestValueError
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.operations.results.database_result import DatabaseResult
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.placement import address_of, cluster_named
from redis_enterprise_services.planning.planned import UserResourceNaming
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree
from redis_enterprise_services.planning.spec.desired_user import DesiredUser
from redis_enterprise_services.planning.tree_check.database_tree_check import DatabaseTreeCheck
from redis_enterprise_services.planning.update.single_site_permissions_planner import (
    SingleSitePermissionsPlanner,
    SiteUpdate,
    same_key,
    site_update,
)
from redis_enterprise_services.planning.update.users_diff import UsersDiff, added_without_password, users_diff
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
from redis_enterprise_services.update.requests.update_database_permissions_request import (
    UpdateDatabasePermissionsRequest,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedPermissionsUpdate(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ConfiguredCluster
    tree: DatabaseTree
    users: list[DesiredUser]

    def site_update(self) -> SiteUpdate:
        return site_update(cluster=self.cluster, tree=self.tree, users=self.users, key_of=same_key)


class SingleSitePermissionsUpdate:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        target_resolver: ClusterTargetResolver,
        users_rules: DesiredUsersRules,
        tree_check: DatabaseTreeCheck,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        planner: SingleSitePermissionsPlanner,
        fields: ClusterApiFields,
        endpoints_field: str,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._target_resolver: ClusterTargetResolver = target_resolver
        self._users_rules: DesiredUsersRules = users_rules
        self._tree_check: DatabaseTreeCheck = tree_check
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._planner: SingleSitePermissionsPlanner = planner
        self._fields: ClusterApiFields = fields
        self._endpoints_field: str = endpoints_field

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
        return PreparedPermissionsUpdate(cluster=cluster, tree=request.database, users=request.users)

    def task_name(self, *, prepared: PreparedPermissionsUpdate) -> str:
        return f"updating the permissions of {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedPermissionsUpdate) -> SagaPlan:
        return self._planner.plan(cluster=prepared.cluster, tree=prepared.tree, users=prepared.users)

    def check_before_start(self, *, prepared: PreparedPermissionsUpdate) -> None:
        update: SiteUpdate = prepared.site_update()
        self._tree_check.ensure_the_whole_tree(
            target=self._target_resolver.target_for(address=address_of(cluster=prepared.cluster)),
            tree=prepared.tree,
            kept_user_names=update.diff.kept_user_names(),
        )
        if update.diff.added:
            self._name_availability.ensure_free(
                clusters=[prepared.cluster],
                requested_names=requested_user_names(
                    database_name=prepared.tree.name,
                    user_names=[user.name for user in update.diff.added],
                    resource_naming=self._resource_naming,
                ),
            )

    def fallback_cluster_url(self, *, prepared: PreparedPermissionsUpdate) -> str:
        return prepared.cluster.api_url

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
        self, *, prepared: PreparedPermissionsUpdate, record: SagaRecord, errors: ErrorSettings
    ) -> list[RemainingResource]:
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        update: SiteUpdate = prepared.site_update()
        if stopped_in_the_irreversible_part(record=record):
            return changes_not_done(
                changes=self._planner.password_changes(update=update), record=record, errors=errors
            ) + remaining_deletions(
                planned_deletions=self._planner.removals(update=update), record=record, errors=errors
            )
        return changes_not_undone(
            changes=[
                *self._planner.reversible_changes(update=update),
                *self._planner.pairs_change(update=update),
            ],
            record=record,
            errors=errors,
        )

    def cluster_of_step(self, *, prepared: PreparedPermissionsUpdate, step_key: str) -> ConfiguredCluster:
        return prepared.cluster

    def _database_result(self, *, prepared: PreparedPermissionsUpdate, record: SagaRecord) -> DatabaseResult:
        update: SiteUpdate = prepared.site_update()
        database: dict[str, JsonValue] = database_read(record=record, key_of=update.key_of)
        return DatabaseResult.model_validate(
            obj={
                "kind": DatabaseKind.SINGLE_SITE,
                "name": database[self._fields.name],
                "memory_size": database[self._fields.memory_size],
                "cluster": updated_cluster_result(
                    cluster=prepared.cluster,
                    record=record,
                    users=prepared.users,
                    passwords_set=passwords_set_by_the_update(
                        users=prepared.users,
                        added_names={user.name for user in update.diff.added},
                        password_changes=self._planner.password_changes(update=update),
                        record=record,
                    ),
                    endpoints_field=self._endpoints_field,
                    key_of=update.key_of,
                ),
            }
        )


def reject_added_users_without_a_password(*, diff: UsersDiff) -> None:
    missing: list[str] = added_without_password(diff=diff)
    if missing:
        message: str = f"users {missing} are added and have no password"
        logger.warning(msg=message)
        raise InvalidRequestValueError(message=message)


type SingleSiteDatabasePermissionsUpdate = CommandStarter[
    UpdateDatabasePermissionsRequest, PreparedPermissionsUpdate
]
