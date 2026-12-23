from enum import StrEnum


class RouteGroup(StrEnum):
    DATABASES = "Databases"
    CRDBS = "Active-Active databases"
    OPERATIONS = "Operations"
    HEALTH = "Health"
