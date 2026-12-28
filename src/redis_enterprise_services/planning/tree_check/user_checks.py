from redis_enterprise_services.dtos.cluster.stored_objects import StoredUser
from redis_enterprise_services.enums.cluster import ClusterResourceKind
from redis_enterprise_services.planning.spec.database_tree import DatabaseTree, UserTree
from redis_enterprise_services.planning.tree_check.tree_findings import TreeFindings


def report_foreign_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    our_user_uids: set[int] = {user.user_uid for user in tree.permissions}
    our_roles: set[int] = {user.role_uid for user in tree.permissions}
    for listed in listed_users:
        if listed.uid not in our_user_uids and set(listed.role_uids or []) & our_roles:
            findings.foreign(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def report_mismatched_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    ours_by_uid: dict[int, UserTree] = {user.user_uid: user for user in tree.permissions}
    for listed in listed_users:
        ours: UserTree | None = ours_by_uid.get(listed.uid)
        if ours and user_differs(listed=listed, ours=ours):
            findings.mismatch(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=listed.uid,
                name=listed.name,
            )


def user_differs(*, listed: StoredUser, ours: UserTree) -> bool:
    return listed.name != ours.user_name or set(listed.role_uids or []) != {ours.role_uid}


def report_missing_users(
    *, findings: TreeFindings, cluster_url: str, tree: DatabaseTree, listed_users: list[StoredUser]
) -> None:
    listed_uids: set[int] = {listed.uid for listed in listed_users}
    for user in tree.permissions:
        if user.user_uid not in listed_uids:
            findings.missing(
                cluster_url=cluster_url,
                resource_type=ClusterResourceKind.USER,
                uid=user.user_uid,
                name=user.user_name,
            )
