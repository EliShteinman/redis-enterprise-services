import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.models import NewUser, UpdateStarted, UserPassword
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class SetUserPasswordInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    name: str
    password: str = Field(repr=False)


class PasswordSet(BaseModel):
    uid: int
    name: str


class SetUserPasswordStep(SagaStep[SetUserPasswordInput, PasswordSet]):
    def __init__(
        self,
        *,
        repository: RestResourceRepository[NewUser],
        action_waiter: PollingActionWaiter,
        target_resolver: ClusterTargetResolver,
    ) -> None:
        self._repository: RestResourceRepository[NewUser] = repository
        self._action_waiter: PollingActionWaiter = action_waiter
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.RETRIABLE

    def execute(self, *, step_input: SetUserPasswordInput, keep_result: KeepResult[PasswordSet]) -> None:
        target: ClusterTarget = self._target_resolver.target_for(address=step_input.cluster)
        started: UpdateStarted = self._repository.start_update(
            target=target, uid=step_input.uid, values=UserPassword(password=step_input.password).model_dump()
        )
        self._action_waiter.wait_until_completed(target=target, action_uid=started.action_uid)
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
