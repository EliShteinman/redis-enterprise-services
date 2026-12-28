from pydantic import BaseModel


class LocalCrdbInstance(BaseModel):
    instance_id: int
    db_uid: int
