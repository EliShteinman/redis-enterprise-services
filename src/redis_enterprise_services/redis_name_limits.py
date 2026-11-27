import re

from pydantic import BaseModel, ConfigDict


class NameLimit(BaseModel):
    model_config = ConfigDict(frozen=True)

    pattern: re.Pattern[str]
    max_length: int


REDIS_DATABASE_NAME: NameLimit = NameLimit(
    pattern=re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$"), max_length=64
)
REDIS_USER_NAME: NameLimit = NameLimit(pattern=re.compile(r"^[ !#-%'-;=?-~]+$"), max_length=255)
REDIS_ACL_AND_ROLE_NAME: NameLimit = NameLimit(
    pattern=re.compile(r"^[a-zA-Z0-9_ ()\[\]@,.;#-]+$"), max_length=255
)
