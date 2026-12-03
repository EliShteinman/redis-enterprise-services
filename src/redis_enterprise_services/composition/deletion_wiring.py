from redis_enterprise_services.composition.command_parts import CommandParts
from redis_enterprise_services.composition.command_starters import CommandStarters
from redis_enterprise_services.deletion.active_active_deletion import (
    ActiveActiveDatabaseDeletion,
    ActiveActiveDeletion,
)
from redis_enterprise_services.deletion.single_site_deletion import (
    SingleSiteDatabaseDeletion,
    SingleSiteDeletion,
)
from redis_enterprise_services.planning.deletion.active_active_deletion_planner import (
    ActiveActiveDeletionPlanner,
)
from redis_enterprise_services.steps.crdb.delete_crdb import DeleteCrdbStep


class DeletionWiring:
    def __init__(self, *, parts: CommandParts, starters: CommandStarters) -> None:
        self.database_deletion: SingleSiteDatabaseDeletion = starters.of(
            kind=SingleSiteDeletion(
                clusters=parts.clusters,
                tree_check=parts.database_tree_check,
                planner=parts.single_site_deletion_planner,
            )
        )
        self.crdb_deletion: ActiveActiveDatabaseDeletion = starters.of(
            kind=ActiveActiveDeletion(
                clusters=parts.clusters,
                tree_check=parts.crdb_tree_check,
                planner=ActiveActiveDeletionPlanner(
                    delete_crdb=DeleteCrdbStep(
                        crdb_deletion=parts.crdb_deletion,
                        databases=parts.resource_kinds.database,
                        clusters=parts.cluster_resources,
                    ),
                    site_planner=parts.single_site_deletion_planner,
                ),
            )
        )
