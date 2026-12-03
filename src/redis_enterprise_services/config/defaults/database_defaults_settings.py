from typing import ClassVar

from redis_enterprise_services.config.topic_settings import TopicSettings, topic_config
from redis_enterprise_services.models.database_values import (
    DatabaseValues,
    DataPersistence,
    ShardKeyRegex,
    SnapshotRule,
)

type ValuesByPersistence = dict[DataPersistence, DatabaseValues]

DEFAULT_DATABASE_VALUES: DatabaseValues = DatabaseValues(
    version="8.4",
    replication=True,
    data_persistence="aof",
    shards_placement="dense",
    proxy_policy="all-master-shards",
)
DEFAULT_PERSISTENCE_VALUES: ValuesByPersistence = {
    "aof": DatabaseValues(aof_policy="appendfsync-every-sec"),
    "snapshot": DatabaseValues(snapshot_policy=[SnapshotRule(secs=3600, writes=1)]),
}
DEFAULT_SHARDING_VALUES: DatabaseValues = DatabaseValues(
    shard_key_regex=[ShardKeyRegex(regex=".*\\{(?<tag>.*)\\}.*"), ShardKeyRegex(regex="(?<tag>.*)")],
    shards_count=2,
)


class DatabaseDefaultsSettings(TopicSettings):
    section: ClassVar[str] = "database_defaults"
    model_config = topic_config(section=section)

    database: DatabaseValues = DEFAULT_DATABASE_VALUES
    persistence_values: ValuesByPersistence = DEFAULT_PERSISTENCE_VALUES
    sharding_values: DatabaseValues = DEFAULT_SHARDING_VALUES
