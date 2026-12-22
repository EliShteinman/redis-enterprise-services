from pydantic import BaseModel, ConfigDict


class ResourceApi(BaseModel):
    model_config = ConfigDict(frozen=True)

    collection_path: str
    item_path: str
    list_fields: tuple[str, ...] = ()
