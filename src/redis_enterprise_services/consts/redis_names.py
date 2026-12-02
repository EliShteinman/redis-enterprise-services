import re

from redis_enterprise_services.models.name_limit import NameLimit

DATABASE_NAME_LIMIT: NameLimit = NameLimit(
    pattern=re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$"), max_length=64
)
USER_NAME_LIMIT: NameLimit = NameLimit(pattern=re.compile(r"^[ !#-%'-;=?-~]+$"), max_length=255)
ACL_AND_ROLE_NAME_LIMIT: NameLimit = NameLimit(
    pattern=re.compile(r"^[a-zA-Z0-9_ ()\[\]@,.;#-]+$"), max_length=255
)
