from enum import StrEnum


class DatabaseKind(StrEnum):
    SINGLE_SITE = "single_site"
    ACTIVE_ACTIVE = "active_active"


class HeldValues(StrEnum):
    NEW = "new"
    OLD = "old"
    BOTH = "both"
    NEITHER = "neither"
