from enum import StrEnum


class Environment(StrEnum):
    DEV = "DEV"
    PROD = "PROD"
    TEST = "TEST"


class ClusterType(StrEnum):
    GENERIC = "generic"
    DEDICATED = "dedicated"


class ClusterApiScheme(StrEnum):
    HTTP = "http"
    HTTPS = "https"


class RoleManagement(StrEnum):
    DB_VIEWER = "db_viewer"
    DB_MEMBER = "db_member"
