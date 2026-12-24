from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.enums.operation_name import OperationName
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.site_change.forced_site_removal_planner import (
    ForcedSiteRemovalPlanner,
)
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.site_change.site_purge_planner import SitePurgePlanner
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemovalPlanner
from redis_enterprise_services.planning.tree_check.detached_site_check import DetachedSiteCheck
from redis_enterprise_services.planning.tree_check.silent_site_check import SilentSiteCheck
from redis_enterprise_services.site_change.crdb_forced_site_removal import (
    CrdbForcedSiteRemoval,
    CrdbForcedSiteRemovalStarter,
)
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAddition, CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.crdb_site_purge import CrdbSitePurge, CrdbSitePurgeStarter
from redis_enterprise_services.site_change.crdb_site_removal import CrdbSiteRemoval, CrdbSiteRemovalStarter
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceStep
from redis_enterprise_services.steps.crdb.force_remove_crdb_instance import ForceRemoveCrdbInstanceStep
from redis_enterprise_services.steps.crdb.purge_crdb_instance import PurgeCrdbInstanceStep
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemoveCrdbInstanceStep
from redis_enterprise_services.timing.sleep import sleep_for


class SiteChangeWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        self.crdb_site_addition: CrdbSiteAdditionStarter = starters.of(
            name=OperationName.CRDB_SITE_ADDITION,
            kind=CrdbSiteAddition(
                clusters=parts.clusters,
                users_rules=DesiredUsersRules(
                    resource_naming=parts.resource_naming, limits=parts.request_limits
                ),
                tree_check=parts.crdb_tree_check,
                name_availability=parts.name_availability,
                resource_naming=parts.resource_naming,
                planner=SiteAdditionPlanner(
                    resource_naming=parts.resource_naming,
                    add_instance=AddCrdbInstanceStep(crdbs=parts.crdbs, crdb_tasks=parts.crdb_tasks),
                    creation_steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                    permissions_steps=parts.permissions_steps,
                ),
            ),
        )
        self.crdb_site_removal: CrdbSiteRemovalStarter = starters.of(
            name=OperationName.CRDB_SITE_REMOVAL,
            kind=CrdbSiteRemoval(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                planner=SiteRemovalPlanner(
                    remove_instance=RemoveCrdbInstanceStep(
                        crdbs=parts.crdbs,
                        crdb_tasks=parts.crdb_tasks,
                        databases=parts.repositories.database,
                    ),
                    creation_steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                    permissions_steps=parts.permissions_steps,
                    deletion_planner=parts.single_site_deletion_planner,
                ),
            ),
        )
        self.crdb_forced_site_removal: CrdbForcedSiteRemovalStarter = starters.of(
            name=OperationName.CRDB_FORCED_SITE_REMOVAL,
            kind=CrdbForcedSiteRemoval(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                silent_site_check=SilentSiteCheck(
                    crdbs=parts.crdbs, retry=SagaSettings.load().step_retry, sleep=sleep_for
                ),
                planner=ForcedSiteRemovalPlanner(
                    force_remove_instance=ForceRemoveCrdbInstanceStep(
                        crdbs=parts.crdbs, crdb_tasks=parts.crdb_tasks
                    ),
                    creation_steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                    permissions_steps=parts.permissions_steps,
                ),
            ),
        )
        self.crdb_site_purge: CrdbSitePurgeStarter = starters.of(
            name=OperationName.CRDB_SITE_PURGE,
            kind=CrdbSitePurge(
                clusters=parts.clusters,
                detached_site_check=DetachedSiteCheck(
                    clusters=parts.clusters,
                    crdbs=parts.crdbs,
                    database_tree_check=parts.database_tree_check,
                ),
                planner=SitePurgePlanner(
                    purge_instance=PurgeCrdbInstanceStep(
                        crdbs=parts.crdbs,
                        crdb_tasks=parts.crdb_tasks,
                        databases=parts.repositories.database,
                    ),
                    deletion_planner=parts.single_site_deletion_planner,
                ),
            ),
        )
