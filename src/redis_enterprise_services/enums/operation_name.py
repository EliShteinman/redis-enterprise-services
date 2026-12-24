from enum import StrEnum


class OperationName(StrEnum):
    DATABASE_CREATION = "database_creation"
    CRDB_CREATION = "crdb_creation"
    DATABASE_DELETION = "database_deletion"
    CRDB_DELETION = "crdb_deletion"
    DATABASE_PERMISSIONS_UPDATE = "database_permissions_update"
    CRDB_PERMISSIONS_UPDATE = "crdb_permissions_update"
    CRDB_SITE_ADDITION = "crdb_site_addition"
    CRDB_SITE_REMOVAL = "crdb_site_removal"
    CRDB_FORCED_SITE_REMOVAL = "crdb_forced_site_removal"
    CRDB_SITE_PURGE = "crdb_site_purge"
    DATABASE_SETTINGS_UPDATE = "database_settings_update"
    CRDB_SETTINGS_UPDATE = "crdb_settings_update"
    DATABASE_DEFAULT_USER_UPDATE = "database_default_user_update"
    CRDB_DEFAULT_USER_UPDATE = "crdb_default_user_update"
    DATABASE_UPGRADE = "database_upgrade"
    CRDB_UPGRADE = "crdb_upgrade"
