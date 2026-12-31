from redis import Redis

from redis_enterprise_services.cluster_failures.cluster_failure_classifier import ClusterFailureClassifier
from redis_enterprise_services.config.service.liveness_settings import LivenessSettings
from redis_enterprise_services.config.service.saga_settings import SagaSettings
from redis_enterprise_services.config.service.state_settings import StateSettings
from redis_enterprise_services.recovery.abandoned_sweep import AbandonedSweep
from redis_enterprise_services.saga.engine.compensator import Compensator
from redis_enterprise_services.saga.engine.saga_executor import SagaExecutor
from redis_enterprise_services.saga.engine.step_runner import StepRunner
from redis_enterprise_services.state.abandoned.redis_abandoned_candidates import RedisAbandonedCandidates
from redis_enterprise_services.state.abandoned.redis_abandoned_finalizer import RedisAbandonedFinalizer
from redis_enterprise_services.state.abandoned.redis_stored_saga_reader import RedisStoredSagaReader
from redis_enterprise_services.state.redis_client import build_redis_client
from redis_enterprise_services.state.redis_heartbeat_store import RedisHeartbeatStore
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_operation_store import RedisOperationStore
from redis_enterprise_services.state.redis_saga_lock import RedisSagaLock
from redis_enterprise_services.state.redis_saga_record_store import RedisSagaRecordStore
from redis_enterprise_services.timing.deadline_polling import DeadlinePolling
from redis_enterprise_services.timing.sleep import sleep_for


class StateWiring:
    def __init__(self, *, liveness: LivenessSettings, deadline_polling: DeadlinePolling) -> None:
        state: StateSettings = StateSettings.load()
        self.redis_client: Redis = build_redis_client(settings=state)
        keys: RedisKeys = RedisKeys(key_prefix=state.key_prefix)
        self.operation_store: RedisOperationStore = RedisOperationStore(
            client=self.redis_client,
            keys=keys,
            finished_record_ttl=state.finished_ttl,
            heartbeat_ttl=liveness.heartbeat_ttl,
        )
        self.heartbeat_store: RedisHeartbeatStore = RedisHeartbeatStore(
            client=self.redis_client, keys=keys, heartbeat_ttl=liveness.heartbeat_ttl
        )
        self.abandoned_sweep: AbandonedSweep = self._abandoned_sweep(keys=keys, state=state)
        self.saga_executor: SagaExecutor = self._saga_executor(
            keys=keys, state=state, deadline_polling=deadline_polling
        )

    def _abandoned_sweep(self, *, keys: RedisKeys, state: StateSettings) -> AbandonedSweep:
        return AbandonedSweep(
            candidates=RedisAbandonedCandidates(client=self.redis_client, keys=keys),
            saga_reader=RedisStoredSagaReader(client=self.redis_client, keys=keys),
            finalizer=RedisAbandonedFinalizer(
                client=self.redis_client, keys=keys, finished_record_ttl=state.finished_ttl
            ),
        )

    def _saga_executor(
        self, *, keys: RedisKeys, state: StateSettings, deadline_polling: DeadlinePolling
    ) -> SagaExecutor:
        saga: SagaSettings = SagaSettings.load()
        classifier: ClusterFailureClassifier = ClusterFailureClassifier()
        return SagaExecutor(
            record_writer=RedisSagaRecordStore(
                client=self.redis_client, keys=keys, finished_record_ttl=state.finished_ttl
            ),
            lock=RedisSagaLock(
                client=self.redis_client, keys=keys, settings=state.lock, deadline_polling=deadline_polling
            ),
            runner=StepRunner(settings=saga, classifier=classifier, sleep=sleep_for),
            compensator=Compensator(settings=saga, classifier=classifier, sleep=sleep_for),
        )
