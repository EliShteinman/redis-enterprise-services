from typing import Literal

from pydantic import BaseModel


class VersionUpgradeBody(BaseModel):
    redis_version: str
    preserve_roles: Literal[True] = True
