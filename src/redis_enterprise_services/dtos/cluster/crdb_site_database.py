from redis_enterprise_services.dtos.cluster.database_fields import DatabaseFields


class CrdbSiteDatabase(DatabaseFields):
    crdt_causal_consistency: bool | None = None
