from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.planning.spec.database_tree import CrdbTree


class DeleteCrdbRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    crdb: CrdbTree
    """The CRDB and, per site, its local database and every user permission, as the last result (of the
    creation or of a permissions update) reported them. The delete removes exactly these objects, and
    refuses when a cluster holds anything else on them or when any site does not answer."""
