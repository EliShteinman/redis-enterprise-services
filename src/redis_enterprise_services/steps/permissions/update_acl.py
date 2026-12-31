import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.databases.value_comparison import held_values_of
from redis_enterprise_services.dtos.cluster.cluster_objects import AclRule, ActionStarted
from redis_enterprise_services.dtos.cluster.stored_objects import StoredAcl
from redis_enterprise_services.dtos.steps.acl_rule_snapshot import AclRuleSnapshot
from redis_enterprise_services.enums.database import HeldValues
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.resources.cluster_object_fields import acl_rule_of
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.saga.contract.saga_step import KeepResult
from redis_enterprise_services.steps.returned_outcome_step import ReturnedOutcomeStep

logger: logging.Logger = logging.getLogger(name=__name__)


class UpdateAclInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    cluster: ClusterAddress
    uid: int
    name: str
    acl_rule: str


class UpdateAclStep(ReturnedOutcomeStep[UpdateAclInput, AclRuleSnapshot]):
    def __init__(
        self,
        *,
        repositories: ResourceRepositoryOpener[NewAcl, StoredAcl],
        update_waiter: ResourceUpdateWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[NewAcl, StoredAcl] = repositories
        self._update_waiter: ResourceUpdateWaiter = update_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: UpdateAclInput, keep_result: KeepResult[AclRuleSnapshot]) -> None:
        held_rule: str = self._held_rule(step_input=step_input)
        keep_result(result=AclRuleSnapshot(uid=step_input.uid, name=step_input.name, old_rule=held_rule))
        if held_rule == step_input.acl_rule:
            logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its rule")
            return
        self._put_rule(step_input=step_input, rule=step_input.acl_rule)

    def look_up_outcome(
        self,
        *,
        step_input: UpdateAclInput,
        kept_result: AclRuleSnapshot | None,
    ) -> AclRuleSnapshot | None:
        if not kept_result:
            return None
        match self._which_rule_is_held(step_input=step_input, old_rule=kept_result.old_rule):
            case HeldValues.NEW:
                self._finish_interrupted_rule_update(step_input=step_input)
                return kept_result
            case HeldValues.BOTH:
                return kept_result
            case HeldValues.OLD:
                return None
            case HeldValues.NEITHER:
                raise holds_neither_rule_error(name=step_input.name, uid=step_input.uid)

    def compensate(self, *, step_input: UpdateAclInput, result: AclRuleSnapshot) -> None:
        match self._which_rule_is_held(step_input=step_input, old_rule=result.old_rule):
            case HeldValues.OLD | HeldValues.BOTH:
                logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its old rule")
            case HeldValues.NEW:
                logger.info(msg=f"restoring the rule of ACL {step_input.name} (uid {step_input.uid})")
                self._put_rule(step_input=step_input, rule=result.old_rule)
            case HeldValues.NEITHER:
                raise changed_after_update_error(name=step_input.name, uid=step_input.uid)

    def _held_rule(self, *, step_input: UpdateAclInput) -> str:
        return acl_rule_of(
            acl=self._repositories.open(address=step_input.cluster).read(uid=step_input.uid).fields
        )

    def _which_rule_is_held(self, *, step_input: UpdateAclInput, old_rule: str) -> HeldValues:
        held_rule: str = self._held_rule(step_input=step_input)
        return held_values_of(holds_new=held_rule == step_input.acl_rule, holds_old=held_rule == old_rule)

    def _finish_interrupted_rule_update(self, *, step_input: UpdateAclInput) -> None:
        self._put_rule(step_input=step_input, rule=step_input.acl_rule)

    def _put_rule(self, *, step_input: UpdateAclInput, rule: str) -> None:
        started: ActionStarted = self._repositories.open(address=step_input.cluster).start_update(
            uid=step_input.uid, change=AclRule(acl=rule)
        )
        self._update_waiter.wait_for_pending_update(cluster=step_input.cluster, action_uid=started.action_uid)


def holds_neither_rule_error(*, name: str, uid: int) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(message=f"ACL {name} (uid {uid}) holds neither its old nor its new rule")


def changed_after_update_error(*, name: str, uid: int) -> UpdateOutcomeUnclearError:
    return UpdateOutcomeUnclearError(
        message=f"ACL {name} (uid {uid}) changed after the update, not restored over that change"
    )
