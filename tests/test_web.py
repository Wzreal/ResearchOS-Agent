import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from researchos import web


def request(gateway, path, data=None, origin="http://127.0.0.1:8765", after=0):
    body = json.dumps(data).encode() if data else b""
    method = "POST" if data else "GET"
    raw = (
        f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8765\r\n"
        f"Origin: {origin}\r\nLast-Event-ID: {after}\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    )
    handler = web.Handler.__new__(web.Handler)
    handler.server = SimpleNamespace(server_port=8765, gateway=gateway)
    handler.client_address = ("127.0.0.1", 1)
    handler.rfile = BytesIO(raw.encode() + body)
    handler.wfile = BytesIO()
    handler.handle_one_request()
    headers, result = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    return int(headers.split()[1]), result


def test_workflow_http(tmp_path):
    gateway = web.Gateway(tmp_path)
    assert b"submitRun" in request(gateway, "/")[1]
    data = {"query": "Compare SQLite and PostgreSQL", "mode": "mock"}
    code, res = request(gateway, "/api/runs", data)
    assert code == 202
    path = "/api/runs/" + json.loads(res)["id"]
    code, stream = request(gateway, path + "/events")
    assert code == 200
    assert b'event: terminal\ndata: "completed"' in stream
    assert b"runtime.task_started" in stream
    assert b"provider_diagnostics" not in stream
    resumed = request(gateway, path + "/events", after=1)[1]
    assert b"id: 1\n" not in resumed and b"id: 2\n" in resumed
    code, res = request(gateway, path + "/result")
    assert code == 200
    files = json.loads(res)
    assert (
        json.loads(files["run_state.json"])["input_snapshot"]["query"] == data["query"]
    )
    assert files["report.md"].startswith("# Research Report")


def test_boundary(tmp_path):
    gateway = web.Gateway(tmp_path)
    submit = "/api/runs"
    data = {"query": "sample", "mode": "real"}
    assert request(gateway, submit, data)[0] == 403
    assert (
        request(gateway, submit, dict(data, mode="mock"), "https://example.org")[0]
        == 403
    )
    assert request(gateway, submit, dict(data, query=" "))[0] == 400
    assert request(gateway, submit, dict(data, root="../"))[0] == 400
    assert request(gateway, "/../README.md")[0] == 404
    assert request(gateway, "/api/config")[1] == b'{"real": false}'
    assert not gateway.jobs


def test_one_shot_and_failure(tmp_path, monkeypatch):
    calls = []

    def reject(root, query, **kwargs):
        calls.append(query)
        raise ValueError("admission failed")

    monkeypatch.setattr(web, "_run_real", reject)
    gateway = web.Gateway(tmp_path, {"acknowledge_real": True})
    data = web.Submission(query="test", mode="real", workflow=True, confirmed=True)
    job = gateway.jobs[gateway.submit(data)]
    assert job.done.wait(5)
    assert calls == ["test"]
    assert b"failed" in "".join(web.frames(job)).encode()
    with pytest.raises(PermissionError):
        gateway.submit(data)
    with pytest.raises(ValueError):
        web.result_files(job)


def test_no_overwrite(tmp_path):
    from researchos.adapters.evaluation_filesystem import (
        FilesystemEvaluationArtifactStore,
    )
    from researchos.application.errors import EvaluationArtifactConflict

    store = FilesystemEvaluationArtifactStore(tmp_path)
    path = tmp_path / "existing.json"
    path.write_bytes(b"old")
    with pytest.raises(EvaluationArtifactConflict):
        store._write(path, b"new", stage="case", artifact_id="x", authority=False)
    assert path.read_bytes() == b"old"


@pytest.mark.parametrize(("limit", "searches"), [(32, 1), (42, 2), (52, 3), (200, 3)])
def test_interactive(tmp_path, monkeypatch, limit, searches):
    from researchos import interactive

    calls = []

    def send(host, path, key, body):
        calls.append(path)
        if path == "/search":
            assert body["search_depth"] == "basic" and not body["auto_parameters"]
            return {
                "results": [
                    {"title": "Docs", "url": "https://example.org", "content": "sample"}
                ]
            }
        assert body["thinking"] == {"type": "disabled"}
        if len(calls) == 1:
            assert "memory" in body["messages"][1]["content"]
            content = {"queries": ["A", "B", "C"]}
        else:
            content = {
                "sections": [{"heading": "Test", "text": "sample", "sources": [1]}]
            }
        return {
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(content)}}
            ]
        }

    monkeypatch.setattr(interactive, "post", send)
    gateway = web.Gateway(tmp_path, interactive=True)
    data = dict(
        query="memory",
        mode="real",
        limit_fen=limit,
        confirmed=True,
        deepseek="private-deepseek",
        tavily="private-tavily",
    )
    code, body = request(gateway, "/api/runs", data)
    assert code == 202
    path = "/api/runs/" + json.loads(body)["id"]
    stream = request(gateway, path + "/events")[1]
    assert b'"completed"' in stream
    files = json.loads(request(gateway, path + "/result")[1])
    state = json.loads(files["run_state.json"])
    assert state["reserved_fen"] == 22 + searches * 10 <= limit
    assert calls == ["/chat/completions"] + ["/search"] * searches + [
        "/chat/completions"
    ]
    assert "sample [1]" in files["report.md"]
    assert all(
        b"private-" not in f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()
    )


def test_interactive_admission(tmp_path, monkeypatch):
    for name in ("DEEPSEEK", "TAVILY"):
        monkeypatch.delenv(f"RESEARCHOS_{name}_API_KEY", raising=False)
    gateway = web.Gateway(tmp_path, interactive=True)
    data = dict(
        query="memory",
        mode="real",
        limit_fen=50,
        confirmed=True,
        deepseek="private-deepseek",
        tavily="private-tavily",
    )
    for change in (
        dict(confirmed=False),
        dict(limit_fen=201),
        dict(limit_fen=31),
        dict(limit_fen=32.5),
        dict(deepseek=None),
        dict(query="private-tavily"),
    ):
        assert request(gateway, "/api/runs", data | change)[0] == 400
    assert not gateway.jobs


def test_interactive_no_retry(tmp_path, monkeypatch):
    from researchos import interactive

    calls = []

    def fail(*args):
        calls.append(1)
        raise TimeoutError("private-data")

    monkeypatch.setattr(interactive, "post", fail)
    gateway = web.Gateway(tmp_path, interactive=True)
    data = dict(
        query="memory",
        mode="real",
        limit_fen=50,
        confirmed=True,
        deepseek="private-deepseek",
        tavily="private-tavily",
    )
    code, body = request(gateway, "/api/runs", data)
    path = "/api/runs/" + json.loads(body)["id"]
    stream = request(gateway, path + "/events")[1]
    assert calls == [1] and b"private-data" not in stream and b'"failed"' in stream
    assert request(gateway, path + "/result")[0] == 409


def test_restart_after_executor_commit(tmp_path, monkeypatch):
    from researchos.application.async_dag_executor import AsyncDAGExecutor

    execute = AsyncDAGExecutor.execute

    async def crash(self, state):
        await execute(self, state)
        raise RuntimeError("simulated loss before publication")

    original = web.Gateway(tmp_path)
    with monkeypatch.context() as m:
        m.setattr(AsyncDAGExecutor, "execute", crash)
        key = original.submit(web.Submission(query="restart demo", mode="mock"))
        job = original.jobs[key]
        assert job.done.wait(60) and not job.result
    trace = job.directory() / "trace.jsonl"
    before = trace.read_bytes()
    assert before.count(b"runtime.task_started") > 0
    assert before.count(b"tool.invocation_started") > 0
    gateway = web.Gateway(tmp_path)
    path = "/api/runs/" + key
    history = json.loads(request(gateway, "/api/runs")[1])
    assert history[0]["resume"]
    assert request(gateway, path + "/resume", {"resume": True})[0] == 202
    assert gateway.jobs[key].done.wait(60)
    assert gateway.jobs[key].result["status"] == "completed"
    after = trace.read_bytes()
    for event in (b"runtime.task_started", b"tool.invocation_started"):
        assert before.count(event) == after.count(event)
    assert request(gateway, path + "/resume", {"resume": True})[0] == 403
    restarted = web.Gateway(tmp_path)
    assert request(restarted, path + "/result")[0] == 200
    assert not json.loads(request(restarted, "/api/runs")[1])[0]["resume"]
    assert request(restarted, path + "/result")[0] == 200


def test_damaged_and_lite_jobs_are_not_resumed(tmp_path):
    gateway = web.Gateway(tmp_path, interactive=True)
    for key in ("a" * 32, "b" * 32):
        folder = tmp_path / key / ("run_" + "f" * 32)
        folder.mkdir(parents=True)
        state = {
            "run_id": folder.name,
            "profile": "interactive-v1",
            "config": {"mode": "real"},
            "status": "running",
        }
        (folder / "run_state.json").write_text(
            json.dumps(state) if key.startswith("a") else "{"
        )
    items = gateway.history()
    assert len(items) == 1 and not items[0]["resume"]
    assert (
        request(gateway, "/api/runs/" + items[0]["id"] + "/resume", {"resume": True})[0]
        == 403
    )
    assert not gateway.jobs
