from typing import Annotated

from pydantic import StringConstraints

type RedisVersion = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,2}\.[0-9]{1,2}$")]
