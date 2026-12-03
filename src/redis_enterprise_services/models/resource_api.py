from pydantic import BaseModel, ConfigDict


class ResourceApi(BaseModel):
    model_config = ConfigDict(frozen=True)

    collection_path: str
    item_path: str
    unreturned_fields: frozenset[str] = frozenset()
    secret_fields: frozenset[str] = frozenset()
    list_fields: tuple[str, ...] = ()
