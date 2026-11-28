from datetime import timedelta
from unittest.mock import MagicMock, create_autospec

import pytest
from redis import Redis

from redis_enterprise_services.enums.saga import SagaStatus
from redis_enterprise_services.saga.contract.saga_record import SagaRecord
from redis_enterprise_services.state.redis_keys import RedisKeys
from redis_enterprise_services.state.redis_saga_record_store import RedisSagaRecordStore


@pytest.mark.parametrize(
    argnames=("status", "expiry_seconds"),
    argvalues=[
        (SagaStatus.SUCCEEDED, timedelta(seconds=600)),
        (SagaStatus.ROLLED_BACK, timedelta(seconds=600)),
        (SagaStatus.REQUIRES_MANUAL_INTERVENTION, None),
        (SagaStatus.RUNNING, None),
    ],
)
def test_only_a_cleanly_ended_saga_is_stored_with_the_expiry(
    status: SagaStatus, expiry_seconds: timedelta | None, state_keys: RedisKeys
) -> None:
    client: MagicMock = create_autospec(spec=Redis, instance=True)
    store: RedisSagaRecordStore = RedisSagaRecordStore(
        client=client, keys=state_keys, finished_ttl=timedelta(seconds=600)
    )

    store.save_final(record=SagaRecord(saga_id="trace-1", status=status, steps=[]))

    assert client.set.call_args.kwargs["ex"] == expiry_seconds
