from redis_enterprise_services.enums.route_group import RouteGroup

STRING_TYPE: str = "string"
INTEGER_TYPE: str = "integer"
ROUTE_GROUP_MEANINGS: dict[RouteGroup, str] = {
    RouteGroup.DATABASES: "Commands on a database on one site.",
    RouteGroup.CRDBS: "Commands on one database that lives on several sites.",
    RouteGroup.OPERATIONS: "The status and the result of every command, by its trace id.",
    RouteGroup.HEALTH: "Whether the process answers requests.",
}
OPENAPI_TAGS: list[dict[str, str]] = [
    {"name": group.value, "description": meaning} for group, meaning in ROUTE_GROUP_MEANINGS.items()
]
