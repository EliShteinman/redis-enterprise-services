import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted, UserPassword
from redis_enterprise_services.dtos.cluster.stored_objects import StoredUser
from redis_enterprise_services.dtos.steps.password_set import PasswordSet
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.models import NewUser
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class SetUserPasswordInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    name: str
    password: str = Field(repr=False)


class SetUserPasswordStep(SagaStep[SetUserPasswordInput, PasswordSet]):
    def __init__(
        self,
        *,
        repositories: ResourceRepositoryOpener[NewUser, StoredUser],
        update_waiter: ResourceUpdateWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[NewUser, StoredUser] = repositories
        self._update_waiter: ResourceUpdateWaiter = update_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE

    def execute(self, *, step_input: SetUserPasswordInput, keep_result: KeepResult[PasswordSet]) -> None:
        self._put_password(step_input=step_input)
        keep_result(result=PasswordSet(uid=step_input.uid, name=step_input.name))

    def find_outcome(
        self,
        *,
        step_input: SetUserPasswordInput,
        kept_result: PasswordSet | None,
        keep_result_if_none_kept: KeepResult[PasswordSet],
    ) -> PasswordSet | None:
        return kept_result

    def compensate(self, *, step_input: SetUserPasswordInput, result: PasswordSet) -> None:
        logger.info(
            msg=f"a password is not undone: user {step_input.name} (uid {step_input.uid}) keeps the new one"
        )

    def _put_password(self, *, step_input: SetUserPasswordInput) -> None:
        started: ActionStarted = self._repositories.open(address=step_input.cluster).start_update(
            uid=step_input.uid, change=UserPassword(password=step_input.password)
        )
        self._update_waiter.wait_for_pending_update(cluster=step_input.cluster, action_uid=started.action_uid)
