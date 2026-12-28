from pydantic import BaseModel


class GrownShards(BaseModel):
    shards_count: int
