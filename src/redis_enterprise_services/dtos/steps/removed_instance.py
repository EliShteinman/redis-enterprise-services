from pydantic import BaseModel


class RemovedInstance(BaseModel):
    instance_id: int
    already_gone: bool
