from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.keys import ADD_INSTANCE_STEP_KEY, lock_keys, locked_user_names
from redis_enterprise_services.planning.planned_resource import PlannedResource
from redis_enterprise_services.planning.site import Site, Sites
from redis_enterprise_services.planning.spec.database_spec import DatabaseUserSpec
from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class SiteAddition(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    sites: Sites
    new_site: Site
    tree: CrdbTree
    users: list[DatabaseUserSpec]

    @property
    def all_sites(self) -> Sites:
        return Sites(members=[*self.sites.members, self.new_site])


def added_instance_resource(*, new_site: Site, tree: CrdbTree) -> PlannedResource:
    return PlannedResource(
        step_key=ADD_INSTANCE_STEP_KEY,
        cluster_url=new_site.cluster.api_url,
        resource_type=ClusterResourceKind.DATABASE,
        name=tree.name,
        crdb_guid=tree.crdb_guid,
    )


def addition_lock_keys(*, addition: SiteAddition) -> list[str]:
    tree: CrdbTree = addition.tree
    return lock_keys(
        clusters=[*addition.sites.clusters, addition.new_site.cluster],
        database_name=tree.name,
        user_names=locked_user_names(
            trees=[site_tree.database_tree(name=tree.name) for site_tree in tree.sites],
            user_names=[user.name for user in addition.users],
        ),
    )
