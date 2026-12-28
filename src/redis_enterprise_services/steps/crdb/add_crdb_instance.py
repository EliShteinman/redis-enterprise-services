import logging
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.crdbs.crdb_compression import compression_on
from redis_enterprise_services.crdbs.crdb_repository_opener import CrdbRepositoryOpener
from redis_enterprise_services.crdbs.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.crdbs.rest_crdb_repository import RestCrdbRepository
from redis_enterprise_services.dtos.cluster.crdb_bodies import CrdbInstance
from redis_enterprise_services.dtos.steps.added_instance import AddedInstance
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, IncompleteClusterObjectError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep

logger: logging.Logger = logging.getLogger(name=__name__)


class AddCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    member: ClusterAddress
    guid: str
    task_id: str


class AddCrdbInstanceStep(SagaStep[AddCrdbInstanceInput, AddedInstance]):
    def __init__(self, *, crdbs: CrdbRepositoryOpener, crdb_tasks: CrdbTasks) -> None:
        self._crdbs: CrdbRepositoryOpener = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: AddCrdbInstanceInput, keep_result: KeepResult[AddedInstance]) -> None:
        try:
            self._send_addition_and_wait(step_input=step_input)
        except CrdbTaskFailedError:
            self._keep_a_partial_add(step_input=step_input, keep=keep_result)
            raise
        keep_result(result=self._added(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: AddCrdbInstanceInput,
        kept_result: AddedInstance | None,
        keep_result_if_none_kept: KeepResult[AddedInstance],
    ) -> AddedInstance | None:
        self._finish_or_keep_a_partial_add(step_input=step_input, keep=keep_result_if_none_kept)
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if not instance:
            logger.info(
                msg=f"{step_input.member.api_url} is not in CRDB {step_input.guid}, so it was not added"
            )
            return None
        found: AddedInstance = AddedInstance(instance_id=instance.id)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: AddCrdbInstanceInput, result: AddedInstance) -> None:
        undo_id: str = undo_task_id(task_id=step_input.task_id)
        for task_id in (step_input.task_id, undo_id):
            self._crdb_tasks.wait_if_running(cluster=step_input.coordinator, task_id=task_id)
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if not instance:
            logger.info(msg=f"{step_input.member.api_url} already left CRDB {step_input.guid}")
            return
        self._send_removal_and_wait(step_input=step_input, instance_id=instance.id, undo_id=undo_id)

    def _send_addition_and_wait(self, *, step_input: AddCrdbInstanceInput) -> None:
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        compression: int = compression_on(
            crdb=coordinator.read(guid=step_input.guid), api_url=step_input.coordinator.api_url
        )
        self._crdb_tasks.send_and_wait(
            send=lambda: coordinator.start_instance_addition(
                guid=step_input.guid,
                member=step_input.member,
                compression=compression,
                task_id=step_input.task_id,
            ),
            cluster=step_input.coordinator,
            task_id=step_input.task_id,
        )

    def _send_removal_and_wait(
        self, *, step_input: AddCrdbInstanceInput, instance_id: int, undo_id: str
    ) -> None:
        logger.info(
            msg=f"removing instance {instance_id} of {step_input.member.api_url} from CRDB {step_input.guid}"
        )
        coordinator: RestCrdbRepository = self._crdbs.open(address=step_input.coordinator)
        self._crdb_tasks.send_and_wait(
            send=lambda: coordinator.start_instance_removal(
                guid=step_input.guid, instance_id=instance_id, task_id=undo_id
            ),
            cluster=step_input.coordinator,
            task_id=undo_id,
        )

    def _finish_or_keep_a_partial_add(
        self, *, step_input: AddCrdbInstanceInput, keep: KeepResult[AddedInstance]
    ) -> None:
        try:
            self._crdb_tasks.finish_if_sent(cluster=step_input.coordinator, task_id=step_input.task_id)
        except CrdbTaskFailedError:
            self._keep_a_partial_add(step_input=step_input, keep=keep)
            raise

    def _keep_a_partial_add(
        self, *, step_input: AddCrdbInstanceInput, keep: KeepResult[AddedInstance]
    ) -> None:
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if instance:
            logger.warning(
                msg=f"the add task of {step_input.member.api_url} failed, but it joined CRDB "
                f"{step_input.guid} as instance {instance.id}, which the undo removes"
            )
            keep(result=AddedInstance(instance_id=instance.id))

    def _added(self, *, step_input: AddCrdbInstanceInput) -> AddedInstance:
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if not instance:
            raise IncompleteClusterObjectError(
                message=f"CRDB {step_input.guid} finished adding {step_input.member.api_url} "
                "without an instance for it"
            )
        return AddedInstance(instance_id=instance.id)

    def _member_instance(self, *, step_input: AddCrdbInstanceInput) -> CrdbInstance | None:
        return (
            self._crdbs.open(address=step_input.coordinator)
            .read(guid=step_input.guid)
            .instance_on(api_url=step_input.member.api_url)
        )
