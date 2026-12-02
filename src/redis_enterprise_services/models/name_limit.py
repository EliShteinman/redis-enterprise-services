import re

from pydantic import BaseModel, ConfigDict, PositiveInt


class NameLimit(BaseModel):
    model_config = ConfigDict(frozen=True)

    pattern: re.Pattern[str]
    max_length: PositiveInt
