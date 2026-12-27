"""End-to-end MOCK acceptance through the ResearchOS web handler."""

import argparse
import hashlib
import json
import subprocess
import sys
import threading
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from researchos import web


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest_tree(directory):
    return {
        path.relative_to(directory).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def request(port, path, data=None, last_id=0):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    headers = {"Origin": f"http://127.0.0.1:{port}", "Last-Event-ID": str(last_id)}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    try:
        conn.request("POST" if data is not None else "GET", path, body, headers)
        response = conn.getresponse()
        result = response.read()
        require(
            response.status == (202 if data is not None else 200),
            f"{path} returned HTTP {response.status}",
        )
        return result
    finally:
        conn.close()


def cli(operation, run_id, directory):
    call = subprocess.run(
        [
            sys.executable,
            "-m",
            "researchos.cli",
            operation,
            run_id,
            "--outputs",
            str(directory),
        ],
        capture_output=True,
        check=True,
        timeout=90,
    )
    return json.loads(call.stdout)


def memory_request(gateway, path, data=None, last_id=0):
    """Invoke the HTTP handler with a byte stream and no socket."""
    body = b"" if data is None else json.dumps(data).encode()
    method = "GET" if data is None else "POST"
    host = "127.0.0.1:8765"
    headers = (
        f"{method} {path} HTTP/1.1\r\nHost: {host}\r\n"
        f"Origin: http://{host}\r\nLast-Event-ID: {last_id}\r\n"
        f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n"
    )
    handler = web.Handler.__new__(web.Handler)
    handler.server = SimpleNamespace(server_port=8765, gateway=gateway)
    handler.client_address = ("127.0.0.1", 1)
    handler.rfile = BytesIO(headers.encode() + body)
    handler.wfile = BytesIO()
    handler.handle_one_request()
    response, result = handler.wfile.getvalue().split(b"\r\n\r\n", 1)
    status = int(response.split()[1])
    require(status == (200 if data is None else 202), f"{path} HTTP {status}")
    return result


@contextmanager
def transport(output, in_memory):
    gateway = web.Gateway(output)
    if in_memory:
        yield memory_request, gateway
        return
    with ThreadingHTTPServer(("127.0.0.1", 0), web.Handler) as server:
        server.gateway = gateway
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield request, server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in-memory", action="store_true", help="No TCP or browser")
    parser.add_argument("query", nargs="*")
    args = parser.parse_args()
    query = " ".join(args.query).strip() or "Compare SQLite and PostgreSQL"
    output = Path("outputs").resolve() / ("check-" + uuid4().hex[:10])
    output.mkdir(parents=True)
    channel = "handler-in-memory" if args.in_memory else "loopback-http"
    print("MOCK / fixed provider fixtures /", channel, flush=True)
    with transport(output, args.in_memory) as (send, destination):
        require(b"submitRun" in send(destination, "/"), "No submission UI")
        job = json.loads(
            send(destination, "/api/runs", {"query": query, "mode": "mock"})
        )
        key = job["id"]
        route = "/api/runs/" + key
        stream = send(destination, route + "/events")
        (output / "events.sse").write_bytes(stream)
        require(b'event: terminal\ndata: "completed"' in stream, "No completed event")
        require(b"runtime.task_started" in stream, "No task starts")
        replay = send(destination, route + "/events", last_id=1)
        require(b"id: 1\n" not in replay and b"id: 2\n" in replay, "SSE replay failed")
        result = json.loads(send(destination, route + "/result"))

    state = json.loads(result["run_state.json"])
    run_id = state["run_id"]
    require(state["input_snapshot"]["query"] == query, "Input mismatch")
    job_root = output / key
    directory = job_root / run_id
    original = digest_tree(directory)
    require(result["report.md"].strip(), "Empty report")
    require(
        result["report.md"].splitlines()
        == (directory / "report.md").read_text(encoding="utf-8").splitlines(),
        "Disk and API disagree for report.md",
    )
    trace = (directory / "trace.jsonl").read_text(encoding="utf-8").splitlines()
    require(
        any("runtime.task_started" in line for line in trace),
        "No matching task on disk",
    )
    inspected = cli("inspect", run_id, job_root)
    require(inspected["checkpoint"]["status"] == "completed", "Checkpoint incomplete")
    resumed = cli("resume", run_id, job_root)
    require(resumed["status"] == "completed", "Terminal resume failed")
    require(
        digest_tree(directory) == original, "Inspect or resume changed stored artifacts"
    )
    summary = {
        "mode": "mock",
        "transport": channel,
        "query": query,
        "run_id": run_id,
        "sse_events": sum(line.startswith(b"id: ") for line in stream.splitlines()),
        "trace_lines": len(trace),
        "verified_terminal_replay": True,
        "file_sha256": original,
    }
    (output / "verification.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("PASS", run_id, summary["sse_events"], "events")
    print("Report:", directory / "report.md")
    print("Verification:", output / "verification.json")


if __name__ == "__main__":
    main()
