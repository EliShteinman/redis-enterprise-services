from pydantic import BaseModel


class CreatedCrdb(BaseModel):
    guid: str
