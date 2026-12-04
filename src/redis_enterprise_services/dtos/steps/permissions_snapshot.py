from pydantic import BaseModel


class ReadPermission(BaseModel):
    user_uid: int
    user_name: str
    role_uid: int
    role_name: str
    acl_uid: int
    acl_rule: str


class PermissionsSnapshot(BaseModel):
    permissions: list[ReadPermission]
