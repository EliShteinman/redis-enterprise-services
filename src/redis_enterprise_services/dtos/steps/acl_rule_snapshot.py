from pydantic import BaseModel


class AclRuleSnapshot(BaseModel):
    uid: int
    name: str
    old_rule: str
