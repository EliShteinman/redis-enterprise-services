from pydantic import BaseModel, ConfigDict, Field


class DatabaseTag(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str = Field(pattern=r'^[^&<>"]+$')
    value: str
