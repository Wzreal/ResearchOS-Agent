"""Local, single-operator gateway. Run from the repository root."""

from __future__ import annotations

import argparse
import json
import os
import re
import threading
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from researchos.cli import _resume_mock, _resume_real, _run_mock, _run_real
from researchos.domain.contracts import TERMINAL_STATUSES, RunInput, RunState
from researchos.interactive import MAXIMUM, MINIMUM, ProviderFailure, run_interactive

ASSETS = {
    "/": ("index.html", "text/html"),
    "/model.js": ("model.js", "text/javascript"),
    "/ui.js": ("ui.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
FILES = (
    "run_state.json",
    "trace.jsonl",
    "checkpoint.json",
    "verification.json",
    "evidence.jsonl",
    "claims.jsonl",
    "report.md",
)
FIELDS = (
    "reserved_fen",
    "limit_fen",
    "task_id",
    "capability_id",
    "action",
    "disposition",
    "finding_count",
    "action_count",
    "decision_count",
    "checkpoint_revision",
)


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    query: str = Field(min_length=1, max_length=2000)
    mode: Literal["mock", "real"]
    limit_fen: int | None = Field(default=None, ge=MINIMUM, le=MAXIMUM)
    deepseek: SecretStr | None = None
    tavily: SecretStr | None = None
    confirmed: bool = False
    workflow: bool = False


@dataclass
class Job:
    root: Path
    done: threading.Event = field(default_factory=threading.Event)
    result: dict[str, str] | None = None
    error: str = ""

    def directory(self):
        return next(
            self.root.glob("run_*/run_state.json"), self.root / "missing" / "none"
        ).parent


class Gateway:
    def __init__(self, root: Path, real=None, *, interactive=False):
        self.interactive = interactive
        self.root = root
        self.real = real
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()

    def saved(self, key):
        if not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError("invalid job")
        job = Job(self.root / key)
        directory = job.directory()
        if (
            job.root.resolve() != self.root.resolve() / key
            or directory.resolve() != job.root.resolve() / directory.name
            or not re.fullmatch("run_[a-f0-9]{32}", directory.name)
        ):
            raise ValueError("invalid run directory")
        raw = (directory / "run_state.json").read_bytes()
        state = json.loads(raw)
        if state["run_id"] != directory.name:
            raise ValueError("run mismatch")
        lite = state.get("profile") == "interactive-v1"
        if not lite:
            RunState.model_validate_json(raw)
        mode = state["config"]["mode"]
        status = state["status"]
        resumable = (
            not lite
            and status not in TERMINAL_STATUSES
            and (
                (mode == "mock" and not state.get("input_redacted"))
                or (mode == "real" and bool(self.real))
            )
        )
        summary = {
            "id": key,
            "mode": mode,
            "query": (state.get("input_snapshot") or {}).get("query", "输入已隐藏")[
                :120
            ],
            "status": status,
            "resume": resumable,
            "profile": "interactive" if lite else "workflow",
        }
        job.result = {"run_id": directory.name, "status": status}
        if lite:
            job.result["profile"] = "interactive-v1"
        job.done.set()
        return job, summary

    def history(self):
        rows = []
        with self.lock:
            for root in self.root.glob("*"):
                key = root.name
                if key in self.jobs and not self.jobs[key].done.is_set():
                    continue
                try:
                    job, summary = self.saved(key)
                    if summary["status"] == "completed":
                        self.jobs[key] = job
                    rows.append((root.stat().st_mtime, summary))
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    continue
        return [
            item for _, item in sorted(rows, key=lambda pair: pair[0], reverse=True)
        ]

    def resume(self, key):
        with self.lock:
            if any(not j.done.is_set() for j in self.jobs.values()):
                raise RuntimeError("busy")
            job, item = self.saved(key)
            if not item["resume"]:
                raise PermissionError("not resumable")
            options = None
            if item["mode"] == "real":
                options, self.real = self.real, None
            run_id = job.result["run_id"]
            job.result = None
            job.done.clear()
            self.jobs[key] = job
            threading.Thread(target=self.recover, args=(job, run_id, options)).start()
            return item

    @staticmethod
    def recover(job, run_id, options):
        try:
            if options is None:
                job.result = _resume_mock(job.root, run_id)
            else:
                job.result = _resume_real(job.root, run_id, **options)
        except Exception:
            job.error = "恢复未完成，请检查持久化状态、配置和授权。"
        finally:
            job.done.set()

    def submit(self, request: Submission):
        RunInput(query=request.query)
        with self.lock:
            if any(not job.done.is_set() for job in self.jobs.values()):
                raise RuntimeError("busy")
            options = None
            if request.workflow:
                if request.mode != "real" or not request.confirmed:
                    raise ValueError("explicit workflow confirmation required")
                if any(
                    field is not None
                    for field in (request.limit_fen, request.deepseek, request.tavily)
                ):
                    raise ValueError(
                        "workflow requires server-side credentials and grant"
                    )
                if not self.real:
                    raise PermissionError("no workflow grant")
                options, self.real = self.real, None
            elif request.mode == "real" and self.interactive:
                if not request.confirmed or request.limit_fen is None:
                    raise ValueError("confirmation and cap required")
                for key in ("deepseek", "tavily"):
                    value = getattr(request, key) or SecretStr(
                        os.getenv(f"RESEARCHOS_{key.upper()}_API_KEY", "")
                    )
                    if not re.fullmatch(
                        r"[A-Za-z0-9_.-]{10,256}", value.get_secret_value()
                    ):
                        raise ValueError("missing key")
                    if value.get_secret_value() in request.query:
                        raise ValueError("credential in query")
                    setattr(request, key, value)
            elif request.mode == "real":
                if not self.real:
                    raise PermissionError("REAL disabled")
                raise ValueError("select and confirm the full workflow")
            key = uuid4().hex
            job = Job(self.root / key)
            job.root.mkdir(parents=True)
            self.jobs[key] = job
            threading.Thread(target=self.execute, args=(job, request, options)).start()
            return key

    @staticmethod
    def execute(job, request, options):
        try:
            if request.mode == "mock":
                job.result = _run_mock(job.root, request.query)
            elif request.limit_fen is not None:
                job.result = run_interactive(
                    job.root,
                    request.query,
                    request.limit_fen,
                    request.deepseek,
                    request.tavily,
                )
            else:
                job.result = _run_real(job.root, request.query, **options)
        except ProviderFailure as exc:
            job.error = str(exc)
        except Exception as exc:
            job.error = "服务连接、运行或返回格式异常。已停止，未自动重试。"
            print("Workflow error:", type(exc).__name__, flush=True)
        finally:
            job.done.set()


def project(line):
    event = json.loads(line)
    attrs = event.get("attributes") or {}
    return {
        **{
            k: event.get(k)
            for k in ("timestamp", "event_type", "run_id", "next_status")
        },
        "attributes": {k: attrs[k] for k in FIELDS if k in attrs},
    }


def frames(job, skip=0):
    offset = count = 0
    while True:
        finished = job.done.is_set()
        trace = job.directory() / "trace.jsonl"
        if trace.is_file():
            with trace.open("rb") as stream:
                stream.seek(offset)
                for line in stream:
                    if not line.endswith(b"\n"):
                        break
                    offset += len(line)
                    count += 1
                    if count > skip:
                        data = json.dumps(project(line))
                        yield f"id: {count}\nevent: trace\ndata: {data}\n\n"
        if finished:
            if job.error:
                yield f"event: problem\ndata: {json.dumps(job.error)}\n\n"
            status = (job.result or {}).get("status", "failed")
            yield f"event: terminal\ndata: {json.dumps(status)}\n\n"
            return
        yield ": keep-alive\n\n"
        job.done.wait(0.4)


def result_files(job):
    if not job.done.is_set() or not job.result or job.result["status"] != "completed":
        raise ValueError("no completed report")
    directory = job.directory()
    if directory.name != job.result["run_id"]:
        raise ValueError("unexpected run")
    names = FILES
    if job.result.get("profile") == "interactive-v1":
        names = ("run_state.json", "trace.jsonl", "interactive.json", "report.md")
    files = {name: (directory / name).read_bytes().decode() for name in names}
    files["trace.jsonl"] = "\n".join(
        json.dumps(project(line)) for line in files["trace.jsonl"].splitlines()
    )
    return files


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        return self.headers.get("Host") == host and (
            origin == f"http://{host}" or (origin is None and self.command == "GET")
        )

    def headers_for(self, status, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'",
        )
        self.end_headers()

    def reply(self, status, data):
        self.headers_for(status, "application/json")
        self.wfile.write(json.dumps(data).encode())

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.reply(403, {})
        resume = re.fullmatch(r"/api/runs/([a-f0-9]{32})/resume", self.path)
        if not resume and self.path != "/api/runs":
            return self.reply(404, {})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384:
                return self.reply(413, {})
            raw = self.rfile.read(size)
            if resume:
                decision = json.loads(raw)
                if decision != {"resume": True} or decision["resume"] is not True:
                    return self.reply(400, {})
                return self.reply(202, self.server.gateway.resume(resume[1]))
            request = Submission.model_validate_json(raw)
            key = self.server.gateway.submit(request)
        except (ValidationError, ValueError):
            return self.reply(400, {})
        except PermissionError:
            return self.reply(403, {})
        except (OSError, KeyError, TypeError, AttributeError):
            return self.reply(404, {})
        except RuntimeError:
            return self.reply(409, {})
        self.reply(202, {"id": key})

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {})
        if self.path in ASSETS:
            name, mime = ASSETS[self.path]
            self.headers_for(200, mime)
            self.wfile.write((Path("web") / name).read_bytes())
            return
        gateway = self.server.gateway
        if self.path == "/api/runs":
            return self.reply(200, gateway.history())
        if self.path == "/api/config":
            if gateway.interactive:
                return self.reply(
                    200,
                    {
                        "real": True,
                        "interactive": True,
                        "workflow": bool(gateway.real),
                        "min_fen": MINIMUM,
                        "max_fen": MAXIMUM,
                        "deepseek": bool(os.getenv("RESEARCHOS_DEEPSEEK_API_KEY")),
                        "tavily": bool(os.getenv("RESEARCHOS_TAVILY_API_KEY")),
                    },
                )
            return self.reply(200, {"real": bool(gateway.real)})
        match = re.fullmatch(r"/api/runs/([a-f0-9]{32})/(events|result)", self.path)
        if match and match[1] not in gateway.jobs:
            try:
                restored, item = gateway.saved(match[1])
                if item["status"] == "completed":
                    gateway.jobs.setdefault(match[1], restored)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                return self.reply(404, {})
        if not match or not (job := gateway.jobs.get(match[1])):
            return self.reply(404, {})
        if match[2] == "result":
            try:
                return self.reply(200, result_files(job))
            except (ValueError, OSError):
                return self.reply(409, {})
        token = self.headers.get("Last-Event-ID", "0")
        if not re.fullmatch("[0-9]{1,12}", token):
            return self.reply(400, {})
        self.headers_for(200, "text/event-stream")
        try:
            for frame in frames(job, int(token)):
                self.wfile.write(frame.encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--interactive-real", action="store_true")
    parser.add_argument("--bundle-path", type=Path)
    parser.add_argument("--expected-commit-sha")
    parser.add_argument("--approved-cost-microunits", type=int)
    parser.add_argument("--acknowledge-real", action="store_true")
    args = vars(parser.parse_args())
    port = args.pop("port")
    open_browser = args.pop("open_browser")
    interactive = args.pop("interactive_real")
    if any(args.values()) and not all(args.values()):
        parser.error("REAL requires all four admission parameters")
    if not Path("web/index.html").is_file():
        parser.error("Run from the repository root")
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.gateway = Gateway(
            Path("outputs/web"),
            args if all(args.values()) else None,
            interactive=interactive,
        )
        url = f"http://127.0.0.1:{server.server_port}"
        print(url, flush=True)
        if open_browser:
            webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    main()
