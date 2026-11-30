import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, TypeAdapter

from redis_enterprise_services.cluster.bodies import parse_cluster_body
from redis_enterprise_services.cluster.cluster_target_resolver import ClusterTargetResolver
from redis_enterprise_services.cluster.models import ClusterAddress, ClusterTarget
from redis_enterprise_services.cluster.waiting.polling_action_waiter import PollingActionWaiter
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.resources.models import AclRule, NewAcl, UpdateStarted
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)

ACL_RULE_ADAPTER: TypeAdapter[AclRule] = TypeAdapter(type=AclRule)


class UpdateAclInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    name: str
    acl_rule: str


class AclRuleSnapshot(BaseModel):
    uid: int
    name: str
    old_rule: str


class UpdateAclStep(SagaStep[UpdateAclInput, AclRuleSnapshot]):
    def __init__(
        self,
        *,
        repository: RestResourceRepository[NewAcl],
        action_waiter: PollingActionWaiter,
        target_resolver: ClusterTargetResolver,
    ) -> None:
        self._repository: RestResourceRepository[NewAcl] = repository
        self._action_waiter: PollingActionWaiter = action_waiter
        self._target_resolver: ClusterTargetResolver = target_resolver

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: UpdateAclInput, keep_result: KeepResult[AclRuleSnapshot]) -> None:
        target: ClusterTarget = self._target(step_input=step_input)
        held_rule: str = self._held_rule(target=target, uid=step_input.uid)
        keep_result(result=AclRuleSnapshot(uid=step_input.uid, name=step_input.name, old_rule=held_rule))
        if held_rule == step_input.acl_rule:
            logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its rule")
            return
        self._put_rule(target=target, uid=step_input.uid, rule=step_input.acl_rule)

    def find_outcome(
        self,
        *,
        step_input: UpdateAclInput,
        kept_result: AclRuleSnapshot | None,
        keep_result_if_none_kept: KeepResult[AclRuleSnapshot],
    ) -> AclRuleSnapshot | None:
        if kept_result is None:
            return None
        target: ClusterTarget = self._target(step_input=step_input)
        held_rule: str = self._held_rule(target=target, uid=step_input.uid)
        if held_rule == step_input.acl_rule:
            if held_rule != kept_result.old_rule:
                self._put_rule(target=target, uid=step_input.uid, rule=step_input.acl_rule)
            return kept_result
        if held_rule == kept_result.old_rule:
            return None
        raise UpdateOutcomeUnclearError(
            message=f"ACL {step_input.name} (uid {step_input.uid}) holds neither its old nor its new rule"
        )

    def compensate(self, *, step_input: UpdateAclInput, result: AclRuleSnapshot) -> None:
        target: ClusterTarget = self._target(step_input=step_input)
        held_rule: str = self._held_rule(target=target, uid=step_input.uid)
        if held_rule == result.old_rule:
            logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its old rule")
            return
        if held_rule != step_input.acl_rule:
            raise UpdateOutcomeUnclearError(
                message=f"ACL {step_input.name} (uid {step_input.uid}) changed after the update, "
                "not restored over that change"
            )
        logger.info(msg=f"restoring the rule of ACL {step_input.name} (uid {step_input.uid})")
        self._put_rule(target=target, uid=step_input.uid, rule=result.old_rule)

    def _held_rule(self, *, target: ClusterTarget, uid: int) -> str:
        return parse_cluster_body(
            body=self._repository.read_created(target=target, uid=uid).fields,
            adapter=ACL_RULE_ADAPTER,
            message_prefix=f"ACL {uid}, unreadable rule",
        ).acl

    def _put_rule(self, *, target: ClusterTarget, uid: int, rule: str) -> None:
        started: UpdateStarted = self._repository.start_update(
            target=target, uid=uid, values=AclRule(acl=rule).model_dump()
        )
        self._action_waiter.wait_until_completed(target=target, action_uid=started.action_uid)

    def _target(self, *, step_input: UpdateAclInput) -> ClusterTarget:
        return self._target_resolver.target_for(address=step_input.cluster)
