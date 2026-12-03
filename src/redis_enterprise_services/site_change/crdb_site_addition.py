import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.commands.command_starter import CommandStarter
from redis_enterprise_services.commands.read_results import active_active_read_result
from redis_enterprise_services.commands.remaining_resources import remaining_not_rolled_back
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.inventory.configured_cluster import ConfiguredCluster
from redis_enterprise_services.operations.operation import Operation
from redis_enterprise_services.operations.remaining_resource import RemainingResource
from redis_enterprise_services.planning.creation.name_availability import (
    NameAvailability,
    RequestedName,
    requested_user_names,
)
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.placement import (
    cluster_named,
    reject_a_cluster_named_by_two_sites,
    reject_clusters_that_cannot_share_a_crdb,
)
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree
from redis_enterprise_services.planning.tree_check.crdb_tree_check import CrdbTreeCheck
from redis_enterprise_services.planning.update.users_diff import as_new_user
from redis_enterprise_services.planning.user_resources import UserResourceNaming
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.saga.plan.saga_plan import SagaPlan
from redis_enterprise_services.site_change.requests.add_crdb_site_request import AddCrdbSiteRequest

logger: logging.Logger = logging.getLogger(name=__name__)


class PreparedSiteAddition(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    new_site: Site
    tree: CrdbTree
    users: list[DatabaseUserSpec]

    def all_sites(self) -> Sites:
        return Sites(members=[*self.sites.members, self.new_site])


class CrdbSiteAddition:
    def __init__(
        self,
        *,
        clusters: list[ConfiguredCluster],
        users_rules: DesiredUsersRules,
        tree_check: CrdbTreeCheck,
        name_availability: NameAvailability,
        resource_naming: UserResourceNaming,
        planner: SiteAdditionPlanner,
    ) -> None:
        self._clusters: list[ConfiguredCluster] = clusters
        self._users_rules: DesiredUsersRules = users_rules
        self._tree_check: CrdbTreeCheck = tree_check
        self._name_availability: NameAvailability = name_availability
        self._resource_naming: UserResourceNaming = resource_naming
        self._planner: SiteAdditionPlanner = planner

    def prepare(self, *, request: AddCrdbSiteRequest) -> PreparedSiteAddition:
        clusters: list[ConfiguredCluster] = [
            cluster_named(clusters=self._clusters, fqdn=site.cluster) for site in request.crdb.sites
        ]
        new_cluster: ConfiguredCluster = cluster_named(clusters=self._clusters, fqdn=request.cluster)
        reject_a_cluster_named_by_two_sites(clusters=[*clusters, new_cluster])
        reject_clusters_that_cannot_share_a_crdb(clusters=[*clusters, new_cluster])
        self._users_rules.ensure_valid(
            database_name=request.crdb.name,
            users=request.users,
            added_names=[user.name for user in request.users],
        )
        logger.info(msg=f"adding {new_cluster.fqdn} to Active-Active {request.crdb.name} is prepared")
        return PreparedSiteAddition(
            sites=Sites.of_crdb(clusters=clusters),
            new_site=Site.of_crdb(cluster=new_cluster),
            tree=request.crdb,
            users=[as_new_user(user=user) for user in request.users],
        )

    def task_name(self, *, prepared: PreparedSiteAddition) -> str:
        return f"adding {prepared.new_site.cluster.fqdn} to Active-Active {prepared.tree.name}"

    def plan(self, *, trace_id: str, prepared: PreparedSiteAddition) -> SagaPlan:
        return self._planner.plan(
            saga_id=trace_id,
            sites=prepared.sites,
            new_site=prepared.new_site,
            tree=prepared.tree,
            users=prepared.users,
        )

    def check_before_start(self, *, prepared: PreparedSiteAddition) -> None:
        self._tree_check.ensure_the_whole_tree(
            tree=prepared.tree,
            addresses=prepared.sites.addresses,
            kept_user_names={user.user_name for site in prepared.tree.sites for user in site.permissions},
        )
        self._name_availability.ensure_free(
            clusters=[prepared.new_site.cluster],
            requested_names=[
                RequestedName(kind=ClusterResourceKind.DATABASE, name=prepared.tree.name),
                *requested_user_names(
                    database_name=prepared.tree.name,
                    user_names=[user.name for user in prepared.users],
                    resource_naming=self._resource_naming,
                ),
            ],
        )

    def fallback_cluster_url(self, *, prepared: PreparedSiteAddition) -> str:
        return prepared.sites.coordinator.cluster.api_url

    def succeeded_operation(
        self, *, trace_id: str, prepared: PreparedSiteAddition, record: SagaRecord
    ) -> Operation:
        return Operation(
            trace_id=trace_id,
            status=OperationStatus.SUCCEEDED,
            database=active_active_read_result(
                guid=str(prepared.tree.crdb_guid),
                sites=prepared.all_sites().members,
                record=record,
                passwords_by_fqdn={
                    prepared.new_site.cluster.fqdn: {user.name: user.password for user in prepared.users}
                },
            ),
        )

    def remaining_resources(
        self, *, prepared: PreparedSiteAddition, record: SagaRecord
    ) -> list[RemainingResource]:
        if record.status is SagaStatus.ROLLED_BACK:
            return []
        return remaining_not_rolled_back(
            planned=self._planner.planned_resources(
                sites=prepared.sites, new_site=prepared.new_site, tree=prepared.tree, users=prepared.users
            ),
            record=record,
        )

    def database_after_failure(self, *, prepared: PreparedSiteAddition, record: SagaRecord) -> None:
        return None

    def cluster_of_step(self, *, prepared: PreparedSiteAddition, step_key: str) -> ConfiguredCluster:
        return prepared.all_sites().cluster_of_step(step_key=step_key)


type CrdbSiteAdditionStarter = CommandStarter[AddCrdbSiteRequest, PreparedSiteAddition]
