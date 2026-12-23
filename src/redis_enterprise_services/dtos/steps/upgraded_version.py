from pydantic import BaseModel


class UpgradedVersion(BaseModel):
    version: str
