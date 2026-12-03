import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.dtos.cluster.cluster_objects import AclRule, ActionStarted
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import UpdateOutcomeUnclearError
from redis_enterprise_services.resources.cluster_object_fields import acl_rule_of
from redis_enterprise_services.resources.models import NewAcl
from redis_enterprise_services.resources.resource_repository_opener import ResourceRepositoryOpener
from redis_enterprise_services.resources.resource_update_waiter import ResourceUpdateWaiter
from redis_enterprise_services.resources.rest_resource_repository import RestResourceRepository
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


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
        repositories: ResourceRepositoryOpener[NewAcl],
        update_waiter: ResourceUpdateWaiter,
    ) -> None:
        self._repositories: ResourceRepositoryOpener[NewAcl] = repositories
        self._update_waiter: ResourceUpdateWaiter = update_waiter

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: UpdateAclInput, keep_result: KeepResult[AclRuleSnapshot]) -> None:
        repository: RestResourceRepository[NewAcl] = self._repositories.open(address=step_input.cluster)
        held_rule: str = acl_rule_of(acl=repository.read(uid=step_input.uid))
        keep_result(result=AclRuleSnapshot(uid=step_input.uid, name=step_input.name, old_rule=held_rule))
        if held_rule == step_input.acl_rule:
            logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its rule")
            return
        self._put_rule(repository=repository, step_input=step_input, rule=step_input.acl_rule)

    def find_outcome(
        self,
        *,
        step_input: UpdateAclInput,
        kept_result: AclRuleSnapshot | None,
        keep_result_if_none_kept: KeepResult[AclRuleSnapshot],
    ) -> AclRuleSnapshot | None:
        if kept_result is None:
            return None
        repository: RestResourceRepository[NewAcl] = self._repositories.open(address=step_input.cluster)
        held_rule: str = acl_rule_of(acl=repository.read(uid=step_input.uid))
        if held_rule == step_input.acl_rule:
            if held_rule != kept_result.old_rule:
                self._put_rule(repository=repository, step_input=step_input, rule=step_input.acl_rule)
            return kept_result
        if held_rule == kept_result.old_rule:
            return None
        raise UpdateOutcomeUnclearError(
            message=f"ACL {step_input.name} (uid {step_input.uid}) holds neither its old nor its new rule"
        )

    def compensate(self, *, step_input: UpdateAclInput, result: AclRuleSnapshot) -> None:
        repository: RestResourceRepository[NewAcl] = self._repositories.open(address=step_input.cluster)
        held_rule: str = acl_rule_of(acl=repository.read(uid=step_input.uid))
        if held_rule == result.old_rule:
            logger.info(msg=f"ACL {step_input.name} (uid {step_input.uid}) already holds its old rule")
            return
        if held_rule != step_input.acl_rule:
            raise UpdateOutcomeUnclearError(
                message=f"ACL {step_input.name} (uid {step_input.uid}) changed after the update, "
                "not restored over that change"
            )
        logger.info(msg=f"restoring the rule of ACL {step_input.name} (uid {step_input.uid})")
        self._put_rule(repository=repository, step_input=step_input, rule=result.old_rule)

    def _put_rule(
        self, *, repository: RestResourceRepository[NewAcl], step_input: UpdateAclInput, rule: str
    ) -> None:
        started: ActionStarted = repository.start_update(
            uid=step_input.uid, values=AclRule(acl=rule).model_dump()
        )
        self._update_waiter.wait_for_pending_update(cluster=step_input.cluster, action_uid=started.action_uid)
