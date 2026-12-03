from enum import StrEnum


class SetMembershipCommand(StrEnum):
    ADD = "SADD"
    REMOVE = "SREM"
