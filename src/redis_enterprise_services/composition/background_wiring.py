from redis_enterprise_services.background.periodic_thread import PeriodicThread
from redis_enterprise_services.background.thread_pool_task_runner import ThreadPoolTaskRunner
from redis_enterprise_services.composition.state_wiring import StateWiring
from redis_enterprise_services.config.service.background_settings import BackgroundSettings
from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.liveness.in_process_operation_heartbeats import InProcessOperationHeartbeats
from redis_enterprise_services.operations.operation_starter import OperationStarter
from redis_enterprise_services.recovery.abandoned_sweep import AbandonedSweep

OPERATION_HEARTBEAT_THREAD_NAME: str = "operation heartbeat"
ABANDONED_SWEEP_THREAD_NAME: str = "abandoned operations sweep"


class BackgroundWiring:
    def __init__(self, *, liveness: LivenessSettings, state: StateWiring) -> None:
        self._task_runner: ThreadPoolTaskRunner = ThreadPoolTaskRunner(settings=BackgroundSettings.load())
        operation_heartbeats: InProcessOperationHeartbeats = InProcessOperationHeartbeats(
            heartbeat_store=state.heartbeat_store
        )
        self.operation_starter: OperationStarter = OperationStarter(
            store=state.operation_store,
            task_runner=self._task_runner,
            operation_heartbeats=operation_heartbeats,
        )
        self._heartbeat_thread: PeriodicThread = PeriodicThread(
            name=OPERATION_HEARTBEAT_THREAD_NAME,
            interval=liveness.heartbeat_interval,
            task=operation_heartbeats.mark_tracked_alive,
        )
        self._abandoned_sweep_thread: PeriodicThread = PeriodicThread(
            name=ABANDONED_SWEEP_THREAD_NAME,
            interval=liveness.abandoned_sweep_interval,
            task=AbandonedSweep(store=state.abandoned_store).sweep,
        )

    def start(self) -> None:
        self._heartbeat_thread.start()
        self._abandoned_sweep_thread.start()

    def stop(self) -> None:
        self._abandoned_sweep_thread.stop()
        self._task_runner.close()
        self._heartbeat_thread.stop()
