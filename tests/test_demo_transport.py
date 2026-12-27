from pathlib import Path
from runpy import run_path

import pytest

demo = run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "verify_demo.py"))
memory_request, transport = demo["memory_request"], demo["transport"]


def test_demo_transport_reaches_handler_without_binding(tmp_path: Path, monkeypatch):
    def unexpected_bind(*args):
        pytest.fail("in-memory acceptance opened a TCP server")

    monkeypatch.setattr("socket.socket.bind", unexpected_bind)
    with transport(tmp_path, in_memory=True) as (request, gateway):
        assert request is memory_request
        assert b"submitRun" in request(gateway, "/")
        assert request(gateway, "/api/config") == b'{"real": false}'
        with pytest.raises(RuntimeError, match="HTTP 403"):
            request(gateway, "/api/runs", {"mode": "real", "query": "test"})
        assert not gateway.jobs
