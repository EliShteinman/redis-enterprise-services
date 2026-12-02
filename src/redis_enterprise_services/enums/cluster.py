from enum import StrEnum


class Environment(StrEnum):
    DEV = "DEV"
    PROD = "PROD"
    TEST = "TEST"


class ClusterType(StrEnum):
    GENERIC = "generic"
    DEDICATED = "dedicated"


class RoleManagement(StrEnum):
    NONE = "none"
    DB_VIEWER = "db_viewer"
    DB_MEMBER = "db_member"
    CLUSTER_VIEWER = "cluster_viewer"
    CLUSTER_MEMBER = "cluster_member"
    USER_MANAGER = "user_manager"
    ADMIN = "admin"


class ClusterResourceKind(StrEnum):
    CRDB = "crdb"
    DATABASE = "database"
    ACL = "acl"
    ROLE = "role"
    USER = "user"
    PERMISSIONS = "permissions"
