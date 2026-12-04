from pydantic import BaseModel


class PasswordSet(BaseModel):
    uid: int
    name: str
