from redis_enterprise_services.planning.keys import crdb_task_id


def test_a_crdb_task_id_never_changes_for_the_same_saga_and_step() -> None:
    assert crdb_task_id(saga_id="trace-1", step_key="crdb") == "ca5bf89a-e84e-5e95-bf3d-9396395ea32b"
