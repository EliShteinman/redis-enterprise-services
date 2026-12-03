import logging
from collections.abc import Callable
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, JsonValue

from redis_enterprise_services.cluster.cluster_connection import ClusterConnection
from redis_enterprise_services.cluster.models import ClusterAddress
from redis_enterprise_services.cluster.waiting.crdb_tasks import CrdbTasks, undo_task_id
from redis_enterprise_services.crdbs.crdb_repositories import CrdbRepositories
from redis_enterprise_services.dtos.cluster.crdb_bodies import CrdbInstance
from redis_enterprise_services.enums.saga import StepKind
from redis_enterprise_services.exceptions.cluster import CrdbTaskFailedError, IncompleteClusterObjectError
from redis_enterprise_services.saga.contract.saga_step import KeepResult, SagaStep
from redis_enterprise_services.steps.cluster_resources import ClusterResourcesOpener

logger: logging.Logger = logging.getLogger(name=__name__)


class AddCrdbInstanceInput(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    coordinator: ClusterAddress
    member: ClusterAddress
    guid: str
    task_id: str


class AddedInstance(BaseModel):
    instance_id: int


class AddCrdbInstanceStep(SagaStep[AddCrdbInstanceInput, AddedInstance]):
    def __init__(
        self, *, crdbs: CrdbRepositories, crdb_tasks: CrdbTasks, clusters: ClusterResourcesOpener
    ) -> None:
        self._crdbs: CrdbRepositories = crdbs
        self._crdb_tasks: CrdbTasks = crdb_tasks
        self._clusters: ClusterResourcesOpener = clusters

    @property
    def kind(self) -> StepKind:
        return StepKind.COMPENSATABLE

    def execute(self, *, step_input: AddCrdbInstanceInput, keep_result: KeepResult[AddedInstance]) -> None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        member: ClusterConnection = self._connection(address=step_input.member)
        compression: int = self._compression_of_the_coordinator(step_input=step_input)
        self._crdb_tasks.send_or_join(
            send=lambda: self._crdbs.on(connection=coordinator).start_instance_addition(
                guid=step_input.guid,
                member=member,
                compression=compression,
                task_id=step_input.task_id,
            ),
            task_id=step_input.task_id,
        )
        self._finish_or_keep_a_partial_add(
            step_input=step_input,
            keep=keep_result,
            wait=lambda: self._crdb_tasks.wait_after_send(connection=coordinator, task_id=step_input.task_id),
        )
        keep_result(result=self._added(step_input=step_input))

    def find_outcome(
        self,
        *,
        step_input: AddCrdbInstanceInput,
        kept_result: AddedInstance | None,
        keep_result_if_none_kept: KeepResult[AddedInstance],
    ) -> AddedInstance | None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        task: JsonValue | None = self._crdb_tasks.task_or_none(
            connection=coordinator, task_id=step_input.task_id
        )
        if task is not None:
            self._finish_or_keep_a_partial_add(
                step_input=step_input,
                keep=keep_result_if_none_kept,
                wait=lambda: self._crdb_tasks.finished_task(
                    connection=coordinator, task=task, task_id=step_input.task_id
                ),
            )
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if instance is None:
            logger.info(
                msg=f"{step_input.member.api_url} is not in CRDB {step_input.guid}, so it was not added"
            )
            return None
        found: AddedInstance = AddedInstance(instance_id=instance.id)
        keep_result_if_none_kept(result=found)
        return found

    def compensate(self, *, step_input: AddCrdbInstanceInput, result: AddedInstance) -> None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        undo_id: str = undo_task_id(task_id=step_input.task_id)
        for task_id in (step_input.task_id, undo_id):
            self._crdb_tasks.settle(connection=coordinator, task_id=task_id)
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if instance is None:
            logger.info(msg=f"{step_input.member.api_url} already left CRDB {step_input.guid}")
            return
        logger.info(
            msg=f"removing instance {instance.id} of {step_input.member.api_url} from CRDB {step_input.guid}"
        )
        self._crdb_tasks.send_or_join(
            send=lambda: self._crdbs.on(connection=coordinator).start_instance_removal(
                guid=step_input.guid, instance_id=instance.id, task_id=undo_id
            ),
            task_id=undo_id,
        )
        self._crdb_tasks.wait_after_send(connection=coordinator, task_id=undo_id)

    def _finish_or_keep_a_partial_add(
        self,
        *,
        step_input: AddCrdbInstanceInput,
        keep: KeepResult[AddedInstance],
        wait: Callable[[], JsonValue],
    ) -> None:
        try:
            wait()
        except CrdbTaskFailedError:
            instance: CrdbInstance | None = self._member_instance(step_input=step_input)
            if instance is not None:
                logger.warning(
                    msg=f"the add task of {step_input.member.api_url} failed, but it joined CRDB "
                    f"{step_input.guid} as instance {instance.id}, which the undo removes"
                )
                keep(result=AddedInstance(instance_id=instance.id))
            raise

    def _added(self, *, step_input: AddCrdbInstanceInput) -> AddedInstance:
        instance: CrdbInstance | None = self._member_instance(step_input=step_input)
        if instance is None:
            raise IncompleteClusterObjectError(
                message=f"CRDB {step_input.guid} finished adding {step_input.member.api_url} "
                "without an instance for it"
            )
        return AddedInstance(instance_id=instance.id)

    def _compression_of_the_coordinator(self, *, step_input: AddCrdbInstanceInput) -> int:
        coordinator: CrdbInstance | None = (
            self._crdbs.on(connection=self._connection(address=step_input.coordinator))
            .read(guid=step_input.guid)
            .instance_on(api_url=step_input.coordinator.api_url)
        )
        if coordinator is None or coordinator.compression is None:
            raise IncompleteClusterObjectError(
                message=f"CRDB {step_input.guid} lists no compression for its instance on "
                f"{step_input.coordinator.api_url}, so the new site cannot match it"
            )
        return coordinator.compression

    def _member_instance(self, *, step_input: AddCrdbInstanceInput) -> CrdbInstance | None:
        coordinator: ClusterConnection = self._connection(address=step_input.coordinator)
        return (
            self._crdbs.on(connection=coordinator)
            .read(guid=step_input.guid)
            .instance_on(api_url=step_input.member.api_url)
        )

    def _connection(self, *, address: ClusterAddress) -> ClusterConnection:
        return self._clusters.open(address=address).connection
