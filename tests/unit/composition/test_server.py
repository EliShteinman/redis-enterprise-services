from unittest.mock import Mock

import pytest

from redis_enterprise_services.composition import server


def test_the_server_answers_a_websocket_upgrade_as_a_plain_request(monkeypatch: pytest.MonkeyPatch) -> None:
    run: Mock = Mock()
    monkeypatch.setattr(target=server.uvicorn, name="run", value=run)
    monkeypatch.setattr(target=server, name="create_app", value=Mock())

    server.serve()

    assert run.call_args.kwargs["ws"] == "none"
