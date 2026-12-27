"""Operator CLI with a strictly read-only Phase 10 inspection path."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from researchos.adapters._snapshot_jsonl import decode_snapshot
from researchos.adapters.sleeper import AsyncioRunCancellationController
from researchos.application.doctor import RealDoctor
from researchos.application.workflow_factory import WorkflowFactory
from researchos.configuration.environment import (
    EnvironmentSecretSource,
    load_real_integration_settings,
)
from researchos.configuration.observability import load_otlp_http_settings
from researchos.configuration.phase10_mock import build_phase10_mock_bundle_v1
from researchos.configuration.phase11 import (
    Phase11BatchCapacity,
    Phase11PaidAdmission,
    Phase11RealBenchmarkBundleV1,
    phase11_real_run_config,
    require_paid_admission,
)
from researchos.domain.claim_extraction_operation import (
    ClaimExtractionOperationEnvelope,
)
from researchos.domain.contracts import (
    TERMINAL_STATUSES,
    BudgetLimits,
    OperatingMode,
    RunConfig,
    RunInput,
    RunState,
)
from researchos.domain.evaluation import EvaluationRun
from researchos.domain.runtime import CheckpointEnvelope
from researchos.domain.synthesis import VerificationResult
from researchos.domain.workflow import WorkflowRuntimeHandoffEnvelope


def _read_json(path: Path, model: type[Any]) -> dict[str, object]:
    """Read one existing authority without directory creation or repair."""

    if not path.exists():
        return {"present": False}
    try:
        value = model.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError):
        return {"present": True, "status": "corrupt"}
    return {"present": True, "status": "valid", "value": value}


def _snapshot_projection(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"present": False}
    try:
        header, records = decode_snapshot(path.read_bytes())
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return {"present": True, "status": "corrupt"}
    return {
        "present": True,
        "status": "valid",
        "revision": header["store_revision"],
        "record_count": len(records),
    }


def _operations_projection(directory: Path) -> dict[str, object]:
    if not directory.exists():
        return {"present": False}
    items = sorted(directory.glob("*.json"))
    try:
        operations = [
            ClaimExtractionOperationEnvelope.model_validate_json(path.read_bytes())
            for path in items
        ]
    except (OSError, ValidationError, ValueError):
        return {"present": True, "status": "corrupt"}
    return {
        "present": True,
        "status": "valid",
        "count": len(operations),
        "statuses": [item.operation.status.value for item in operations],
    }


def inspect_run(root: str | Path, run_id: str) -> dict[str, object]:
    """Return a safe projection without constructing a mutable store."""

    base = Path(root).resolve()
    safe = "abcdefghijklmnopqrstuvwxyz0123456789_-"
    if not run_id or any(char not in safe for char in run_id):
        raise ValueError("unsafe run ID")
    run_dir = (base / run_id).resolve()
    if run_dir.parent != base:
        raise ValueError("run path escapes output root")
    state_result = _read_json(run_dir / "run_state.json", RunState)
    state = state_result.pop("value", None)
    if state is None:
        return {"run_id": run_id, "run": state_result}
    assert isinstance(state, RunState)
    handoff = _read_json(
        run_dir / "workflow_runtime_handoff.json", WorkflowRuntimeHandoffEnvelope
    )
    checkpoint = _read_json(run_dir / "checkpoint.json", CheckpointEnvelope)
    handoff_value = handoff.pop("value", None)
    checkpoint_value = checkpoint.pop("value", None)
    verification = _read_json(run_dir / "verification.json", VerificationResult)
    verification.pop("value", None)
    evaluations = sorted((base / "evaluations").glob("*/evaluation.json"))
    evaluation_results = []
    for path in evaluations:
        result = _read_json(path, EvaluationRun)
        value = result.get("value")
        if isinstance(value, EvaluationRun) and any(
            case.run_id == state.run_id for case in value.cases
        ):
            evaluation_results.append(result)
    for result in evaluation_results:
        result.pop("value", None)
    return {
        "run_id": state.run_id,
        "revision": state.revision,
        "status": state.status.value,
        "input_redacted": state.input_redacted,
        "workflow_handoff": (
            {**handoff, "status": handoff_value.handoff.status.value}
            if handoff_value is not None
            else handoff
        ),
        "checkpoint": (
            {
                **checkpoint,
                "status": checkpoint_value.checkpoint.executor_status.value,
                "revision": checkpoint_value.checkpoint.checkpoint_revision,
                "task_counts": {
                    status: sum(
                        task.status.value == status
                        for task in checkpoint_value.checkpoint.task_states
                    )
                    for status in sorted(
                        {
                            task.status.value
                            for task in checkpoint_value.checkpoint.task_states
                        }
                    )
                },
            }
            if checkpoint_value is not None
            else checkpoint
        ),
        "evidence": _snapshot_projection(run_dir / "evidence.jsonl"),
        "claim_extraction_operations": _operations_projection(
            run_dir / "claim_extraction_operations"
        ),
        "claim_graph": _snapshot_projection(run_dir / "claims.jsonl"),
        "verification": verification,
        "evaluation": (
            {"present": False}
            if not evaluation_results
            else {"present": True, "runs": evaluation_results}
        ),
    }


def _mock_config() -> RunConfig:
    allocation = build_phase10_mock_bundle_v1().workflow_profile.budget.allocation
    return RunConfig(
        mode=OperatingMode.MOCK,
        budget_limits=BudgetLimits(
            max_duration_seconds=allocation.total.duration_milliseconds // 1_000,
            max_tokens=allocation.total.tokens,
            max_cost_microunits=allocation.total.cost_microunits,
            max_tool_calls=allocation.total.tool_calls,
        ),
        allowed_capability_ids=("read", "search"),
    )


def _mock_result(state: RunState) -> dict[str, str]:
    bundle = build_phase10_mock_bundle_v1()
    return {
        "run_id": state.run_id,
        "status": state.status.value,
        "mock_bundle_id": bundle.bundle_id,
        "mock_bundle_version": bundle.bundle_version,
        "workflow_profile_hash": bundle.workflow_profile.profile_hash,
    }


def _run_mock(root: str | Path, query: str) -> dict[str, str]:
    bundle = build_phase10_mock_bundle_v1()
    coordinator = WorkflowFactory(root).build_mock(bundle=bundle, query=query)
    state = asyncio.run(
        coordinator.create_and_execute(RunInput(query=query), _mock_config())
    )
    return _mock_result(state)


def _resume_mock(root: str | Path, run_id: str) -> dict[str, str]:
    base = Path(root).resolve()
    state_result = _read_json(base / run_id / "run_state.json", RunState)
    state = state_result.get("value")
    if not isinstance(state, RunState):
        raise ValueError("persisted Run is missing or corrupt")
    if state.config.mode is not OperatingMode.MOCK or state.input_redacted:
        raise ValueError("persisted Run is not resumable with phase10_mock@1")
    bundle = build_phase10_mock_bundle_v1()
    handoff_result = _read_json(
        base / run_id / "workflow_runtime_handoff.json", WorkflowRuntimeHandoffEnvelope
    )
    if handoff_result.get("status") == "corrupt":
        raise ValueError("persisted workflow profile differs from phase10_mock@1")
    handoff = handoff_result.get("value")
    if handoff is not None and (
        handoff.handoff.workflow_profile_hash != bundle.workflow_profile.profile_hash
        or handoff.handoff.mock_bundle_id != bundle.bundle_id
        or handoff.handoff.mock_bundle_version != bundle.bundle_version
        or handoff.handoff.mock_bundle_hash != bundle.bundle_hash
    ):
        raise ValueError("persisted workflow profile differs from phase10_mock@1")
    coordinator = WorkflowFactory(base).build_mock(
        bundle=bundle, query=state.input_snapshot.query
    )
    resumed = asyncio.run(
        coordinator.resume_and_execute(
            run_id,
            expected_input=RunInput(query=state.input_snapshot.query),
            expected_config=_mock_config(),
        )
    )
    return _mock_result(resumed)


def _resume_real(
    root: str | Path,
    run_id: str,
    *,
    bundle_path: str | Path,
    expected_commit_sha: str,
    approved_cost_microunits: int,
    acknowledge_real: bool,
) -> dict[str, str]:
    base = Path(root).resolve()
    state_result = _read_json(base / run_id / "run_state.json", RunState)
    state = state_result.get("value")
    if not isinstance(state, RunState) or state.config.mode is not OperatingMode.REAL:
        raise ValueError("persisted Run is not resumable as Phase 11 REAL")
    bundle = Phase11RealBenchmarkBundleV1.model_validate_json(
        Path(bundle_path).read_bytes()
    )
    current_commit_sha = _git_output("rev-parse", "HEAD")
    admission = Phase11PaidAdmission(
        expected_commit_sha=expected_commit_sha,
        approved_cost_microunits=approved_cost_microunits,
        real_acknowledged=acknowledge_real,
    )
    if (
        expected_commit_sha != current_commit_sha
        or current_commit_sha != bundle.system_commit_sha
        or bundle.system_commit_sha != bundle.workflow_profile.system_commit_sha
    ):
        raise ValueError("expected HEAD and Phase 11 bundle commit pins must match")
    require_paid_admission(
        admission,
        current_commit_sha=current_commit_sha,
        is_clean=not _git_output("status", "--porcelain"),
        approved_ref=_git_output("branch", "--show-current") in bundle.approved_refs,
        # RunState usage is not an aggregate provider invoice or remaining
        # workflow allowance. Conservatively reserve the full pinned limit
        # for any nonterminal resume before binding REAL adapters.
        next_reservation_microunits=(
            0
            if state.status in TERMINAL_STATUSES
            else bundle.workflow_profile.budget.allocation.total.cost_microunits
        ),
    )
    _require_bundle_cost_ceiling(bundle, approved_cost_microunits)
    settings = load_real_integration_settings(require_phase10_roles=True)
    config = phase11_real_run_config(bundle, settings)
    coordinator = WorkflowFactory(base).build_real(
        bundle=bundle, settings=settings, secrets=EnvironmentSecretSource()
    )
    resumed = asyncio.run(
        coordinator.resume_and_execute(
            run_id,
            expected_input=RunInput(query=state.input_snapshot.query),
            expected_config=config,
        )
    )
    return {"run_id": resumed.run_id, "status": resumed.status.value}


def _git_output(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, check=True, text=True)
    return result.stdout.strip()


def _require_bundle_cost_ceiling(
    bundle: Phase11RealBenchmarkBundleV1, approved_cost_microunits: int
) -> None:
    if approved_cost_microunits > bundle.max_batch_cost_microunits:
        raise ValueError("REAL approved cost exceeds bundle cost ceiling")


def _run_real(
    root: str | Path,
    query: str,
    *,
    bundle_path: str | Path,
    expected_commit_sha: str,
    approved_cost_microunits: int,
    acknowledge_real: bool,
) -> dict[str, str]:
    """Execute only after all non-provider Phase 11 admissions succeed."""

    bundle = Phase11RealBenchmarkBundleV1.model_validate_json(
        Path(bundle_path).read_bytes()
    )
    admission = Phase11PaidAdmission(
        expected_commit_sha=expected_commit_sha,
        approved_cost_microunits=approved_cost_microunits,
        real_acknowledged=acknowledge_real,
    )
    current_commit_sha = _git_output("rev-parse", "HEAD")
    if (
        expected_commit_sha != current_commit_sha
        or current_commit_sha != bundle.system_commit_sha
        or bundle.system_commit_sha != bundle.workflow_profile.system_commit_sha
    ):
        raise ValueError("expected HEAD and Phase 11 bundle commit pins must match")
    require_paid_admission(
        admission,
        current_commit_sha=current_commit_sha,
        is_clean=not _git_output("status", "--porcelain"),
        approved_ref=_git_output("branch", "--show-current") in bundle.approved_refs,
        next_reservation_microunits=bundle.workflow_profile.budget.allocation.total.cost_microunits,
    )
    _require_bundle_cost_ceiling(bundle, approved_cost_microunits)
    settings = load_real_integration_settings(require_phase10_roles=True)
    config = phase11_real_run_config(bundle, settings)
    coordinator = WorkflowFactory(root).build_real(
        bundle=bundle, settings=settings, secrets=EnvironmentSecretSource()
    )
    state = asyncio.run(coordinator.create_and_execute(RunInput(query=query), config))
    return {"run_id": state.run_id, "status": state.status.value}


def _benchmark_real(
    root: str | Path,
    *,
    bundle_path: str | Path,
    expected_commit_sha: str,
    approved_cost_microunits: int,
    acknowledge_real: bool,
    case_id: str | None = None,
) -> dict[str, dict[str, str]]:
    """Run the fixed benchmark with one transient batch-cost admission."""

    bundle = Phase11RealBenchmarkBundleV1.model_validate_json(
        Path(bundle_path).read_bytes()
    )
    current = _git_output("rev-parse", "HEAD")
    if (
        expected_commit_sha != current
        or current != bundle.system_commit_sha
        or current != bundle.workflow_profile.system_commit_sha
    ):
        raise ValueError("expected HEAD and Phase 11 bundle commit pins must match")
    admission = Phase11PaidAdmission(
        expected_commit_sha=expected_commit_sha,
        approved_cost_microunits=approved_cost_microunits,
        real_acknowledged=acknowledge_real,
    )
    require_paid_admission(
        admission,
        current_commit_sha=current,
        is_clean=not _git_output("status", "--porcelain"),
        approved_ref=_git_output("branch", "--show-current") in bundle.approved_refs,
        next_reservation_microunits=0,
    )
    cases = bundle.benchmark.cases
    if case_id is not None:
        cases = tuple(item for item in cases if item.case_id == case_id)
        if len(cases) != 1:
            raise ValueError("Phase 11 benchmark case ID is unknown")
    _require_bundle_cost_ceiling(bundle, approved_cost_microunits)
    capacity = Phase11BatchCapacity(approved_cost_microunits)
    reservation = bundle.workflow_profile.budget.allocation.total.cost_microunits
    # Admit the entire requested batch before the first provider dispatch.
    capacity.reserve(reservation * len(cases))
    settings = load_real_integration_settings(require_phase10_roles=True)
    config = phase11_real_run_config(bundle, settings)
    result: dict[str, dict[str, str]] = {}
    for case in cases:
        factory = WorkflowFactory(root)
        coordinator = factory.build_real(
            bundle=bundle, settings=settings, secrets=EnvironmentSecretSource()
        )
        state = asyncio.run(
            coordinator.create_and_execute(RunInput(query=case.query), config)
        )
        evaluation = asyncio.run(
            factory.evaluate_phase11(
                bundle=bundle,
                run_id=state.run_id,
                case_id=case.case_id,
                cancellation=AsyncioRunCancellationController().signal_for_attempt(),
            )
        )
        result[case.case_id] = {
            "run_id": state.run_id,
            "status": state.status.value,
            "eval_run_id": evaluation.eval_run_id,
        }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="researchos")
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor")
    doctor.add_argument("--real", action="store_true", required=True)
    doctor.add_argument("--probe-paid", action="store_true")
    doctor.add_argument("--probe-writes", action="store_true")
    run = commands.add_parser("run")
    run.add_argument("question")
    run.add_argument("--mode", choices=("mock", "real"), required=True)
    run.add_argument("--outputs", default="outputs")
    run.add_argument("--phase11-bundle")
    run.add_argument("--expected-commit-sha")
    run.add_argument("--approved-cost-microunits", type=int)
    run.add_argument("--acknowledge-real", action="store_true")
    benchmark = commands.add_parser("benchmark")
    benchmark.add_argument("--outputs", default="outputs")
    benchmark.add_argument("--phase11-bundle", required=True)
    benchmark.add_argument("--expected-commit-sha", required=True)
    benchmark.add_argument("--approved-cost-microunits", type=int, required=True)
    benchmark.add_argument("--acknowledge-real", action="store_true", required=True)
    benchmark.add_argument("--case-id")
    resume = commands.add_parser("resume")
    resume.add_argument("run_id")
    resume.add_argument("--outputs", default="outputs")
    resume.add_argument("--phase11-bundle")
    resume.add_argument("--expected-commit-sha")
    resume.add_argument("--approved-cost-microunits", type=int)
    resume.add_argument("--acknowledge-real", action="store_true")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("run_id")
    inspect.add_argument("--outputs", default="outputs")
    args = parser.parse_args(argv)
    if args.command == "inspect":
        print(json.dumps(inspect_run(args.outputs, args.run_id), sort_keys=True))
        return 0
    if args.command == "run":
        if args.mode == "real":
            if (
                args.phase11_bundle is None
                or args.expected_commit_sha is None
                or args.approved_cost_microunits is None
                or not args.acknowledge_real
            ):
                raise SystemExit(
                    "REAL requires --phase11-bundle, --expected-commit-sha, "
                    "--approved-cost-microunits, and --acknowledge-real"
                )
            print(
                json.dumps(
                    _run_real(
                        args.outputs,
                        args.question,
                        bundle_path=args.phase11_bundle,
                        expected_commit_sha=args.expected_commit_sha,
                        approved_cost_microunits=args.approved_cost_microunits,
                        acknowledge_real=args.acknowledge_real,
                    ),
                    sort_keys=True,
                )
            )
            return 0
        print(json.dumps(_run_mock(args.outputs, args.question), sort_keys=True))
        return 0
    if args.command == "benchmark":
        print(
            json.dumps(
                _benchmark_real(
                    args.outputs,
                    bundle_path=args.phase11_bundle,
                    expected_commit_sha=args.expected_commit_sha,
                    approved_cost_microunits=args.approved_cost_microunits,
                    acknowledge_real=args.acknowledge_real,
                    case_id=args.case_id,
                ),
                sort_keys=True,
            )
        )
        return 0
    if args.command == "resume":
        persisted = _read_json(
            Path(args.outputs).resolve() / args.run_id / "run_state.json", RunState
        ).get("value")
        if (
            isinstance(persisted, RunState)
            and persisted.config.mode is OperatingMode.REAL
        ):
            if (
                args.phase11_bundle is None
                or args.expected_commit_sha is None
                or args.approved_cost_microunits is None
                or not args.acknowledge_real
            ):
                raise SystemExit(
                    "REAL resume requires --phase11-bundle, --expected-commit-sha, "
                    "--approved-cost-microunits, and --acknowledge-real"
                )
            print(
                json.dumps(
                    _resume_real(
                        args.outputs,
                        args.run_id,
                        bundle_path=args.phase11_bundle,
                        expected_commit_sha=args.expected_commit_sha,
                        approved_cost_microunits=args.approved_cost_microunits,
                        acknowledge_real=args.acknowledge_real,
                    ),
                    sort_keys=True,
                )
            )
            return 0
        print(json.dumps(_resume_mock(args.outputs, args.run_id), sort_keys=True))
        return 0
    if args.command in {"run", "resume"}:
        raise SystemExit(
            f"{args.command} requires an explicit Phase 10 fixture/profile; "
            "no implicit MOCK workflow is available"
        )
    settings = load_real_integration_settings()
    report = RealDoctor(
        settings=settings,
        secrets=EnvironmentSecretSource(),
        observability=load_otlp_http_settings(),
    ).run(probe_paid=args.probe_paid, probe_writes=args.probe_writes)
    print(json.dumps(report.model_dump(mode="json"), sort_keys=True))
    return 0 if all(item.status.value != "fail" for item in report.checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
