from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.planning.creation.request_rules import DesiredUsersRules
from redis_enterprise_services.planning.site_change.site_addition_planner import SiteAdditionPlanner
from redis_enterprise_services.planning.site_change.site_removal_planner import SiteRemovalPlanner
from redis_enterprise_services.site_change.crdb_site_addition import CrdbSiteAddition, CrdbSiteAdditionStarter
from redis_enterprise_services.site_change.crdb_site_removal import CrdbSiteRemoval, CrdbSiteRemovalStarter
from redis_enterprise_services.steps.crdb.add_crdb_instance import AddCrdbInstanceStep
from redis_enterprise_services.steps.crdb.remove_crdb_instance import RemoveCrdbInstanceStep


class SiteChangeWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        self.crdb_site_addition: CrdbSiteAdditionStarter = starters.of(
            kind=CrdbSiteAddition(
                clusters=parts.clusters,
                users_rules=DesiredUsersRules(resource_naming=parts.resource_naming),
                tree_check=parts.crdb_tree_check,
                name_availability=parts.name_availability,
                resource_naming=parts.resource_naming,
                planner=SiteAdditionPlanner(
                    resource_naming=parts.resource_naming,
                    add_instance=AddCrdbInstanceStep(
                        crdbs=parts.crdbs, crdb_tasks=parts.crdb_tasks, clusters=parts.cluster_resources
                    ),
                    creation_steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                    permissions_steps=parts.permissions_steps,
                ),
            )
        )
        self.crdb_site_removal: CrdbSiteRemovalStarter = starters.of(
            kind=CrdbSiteRemoval(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                planner=SiteRemovalPlanner(
                    remove_instance=RemoveCrdbInstanceStep(
                        crdbs=parts.crdbs,
                        crdb_tasks=parts.crdb_tasks,
                        databases=parts.resource_kinds.database,
                        clusters=parts.cluster_resources,
                    ),
                    creation_steps=parts.creation_steps,
                    active_active_steps=parts.active_active_steps,
                    permissions_steps=parts.permissions_steps,
                    deletion_planner=parts.single_site_deletion_planner,
                ),
            )
        )
