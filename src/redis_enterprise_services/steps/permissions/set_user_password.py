import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.dtos.cluster.cluster_objects import ActionStarted, UserPassword
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.resources.models import NewUser
from redis_enterprise_services.resources.resource_kind import ResourceKind
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResources, ClusterResourcesOpener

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
        resource_kind: ResourceKind[NewUser],
        action_waiter: PollingActionWaiter,
        clusters: ClusterResourcesOpener,
    ) -> None:
        self._resource_kind: ResourceKind[NewUser] = resource_kind
        self._action_waiter: PollingActionWaiter = action_waiter
        self._clusters: ClusterResourcesOpener = clusters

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
        cluster: ClusterResources = self._clusters.open(address=step_input.cluster)
        started: ActionStarted = cluster.of_kind(kind=self._resource_kind).start_update(
            uid=step_input.uid, values=UserPassword(password=step_input.password).model_dump()
        )
        self._action_waiter.wait_until_completed(connection=cluster.connection, action_uid=started.action_uid)
