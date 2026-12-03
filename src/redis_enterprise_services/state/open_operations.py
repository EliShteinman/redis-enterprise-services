from redis_enterprise_services.enums.operation import OperationStatus
from redis_enterprise_services.enums.redis_set import SetMembershipCommand


def open_set_command(*, status: OperationStatus) -> SetMembershipCommand:
    return SetMembershipCommand.ADD if status is OperationStatus.RUNNING else SetMembershipCommand.REMOVE
