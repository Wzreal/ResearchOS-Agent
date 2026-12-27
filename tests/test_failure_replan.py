from __future__ import annotations

import asyncio

import pytest
from planning_fixtures import planning_policy
from runtime_fixtures import build_executor, runtime_example
from test_async_dag_executor import HangingSleeper, success_fixtures

from researchos.adapters.mock_execution import (
    ExecutionFixture,
    ExecutionFixtureKey,
    MockTaskExecutionBackend,
    successful_result,
)
from researchos.application.async_dag_executor import AsyncDAGExecutor
from researchos.domain.contracts import TraceEventType
from researchos.domain.runtime import (
    ExecutionResultStatus,
    ExecutorStatus,
    IdempotencyMode,
    RuntimeResourceAmount,
    TaskExecutionResult,
    TaskStatus,
    UsageCertainty,
)


def _failed_execution(
    *, unknown=False, budget=None, max_replans=1, idempotency=IdempotencyMode.IDEMPOTENT
):
    example = runtime_example(max_replans=max_replans, idempotency=idempotency)
    fixtures = success_fixtures()
    fixtures[ExecutionFixtureKey("task_a", 1)] = ExecutionFixture(
        result=TaskExecutionResult(
            status=ExecutionResultStatus.FAILED,
            failure_code="source_unavailable",
            usage=None if unknown else RuntimeResourceAmount(tokens=1),
            usage_certainty=UsageCertainty.UNKNOWN if unknown else UsageCertainty.EXACT,
        )
    )
    backend = MockTaskExecutionBackend(fixtures)
    executor, manager, store, cancellation, _ = build_executor(example, backend)
    executor._sleeper = HangingSleeper()
    executor.initialize(
        example.state,
        example.dag,
        example.policy,
        replan_context=example.context,
        budget_limits=budget,
    )
    summary = asyncio.run(executor.execute(example.state))
    assert summary.failed == summary.blocked == summary.succeeded == 1
    return example, executor, manager, store, cancellation, backend


def test_replacement_dag_keeps_committed_work_and_resumes_after_restart():
    example, executor, manager, store, cancellation, first = _failed_execution()
    before = store.load(example.state.run_id)
    assert executor.recover_failed_branches(example.state, planning_policy())
    after = store.load(example.state.run_id)
    assert after.budget == before.budget
    assert after.replan.completed_replans == after.replan.slots_used == 1
    assert after.executor_status is ExecutorStatus.INITIALIZED
    assert after.dag_hash != before.dag_hash
    original_success = next(t for t in before.task_states if t.task_id == "task_b")
    assert original_success in after.task_states
    event = next(
        e
        for e in example.trace.read(example.state.run_id)
        if e.event_type is TraceEventType.RUNTIME_REPLAN_APPLIED
    )
    replacements = event.attributes["replacements"]
    assert set(replacements) == {"task_a", "task_c"}
    assert {t["task_id"] for t in event.attributes["retired_tasks"]} == {
        "task_a",
        "task_c",
    }
    by_id = {t.task_id: t for t in after.dag.tasks}
    assert "alternative" in by_id[replacements["task_a"]].objective
    assert (
        by_id[replacements["task_c"]].dependencies[0].task_id == replacements["task_a"]
    )
    assert by_id["task_b"] == next(t for t in before.dag.tasks if t.task_id == "task_b")
    # Simulate death after the atomic replacement commit, before any new call.
    second = MockTaskExecutionBackend(
        {
            ExecutionFixtureKey(new, 1): ExecutionFixture(
                result=successful_result(
                    usage=RuntimeResourceAmount(tokens=2),
                    output_ids=tuple(o.output_id for o in by_id[new].expected_outputs),
                )
            )
            for new in replacements.values()
        }
    )
    restarted = AsyncDAGExecutor(
        checkpoints=manager,
        backend=second,
        clock=example.clock,
        sleeper=HangingSleeper(),
        cancellation=cancellation,
    )
    summary = asyncio.run(restarted.execute(example.state))
    final = store.load(example.state.run_id)
    assert summary.succeeded == 3 and summary.failed == summary.blocked == 0
    assert [r.task_id for r in second.requests] == [
        replacements["task_a"],
        replacements["task_c"],
    ]
    assert {r.task_id for r in first.requests} == {"task_a", "task_b"}
    assert original_success in final.task_states
    assert final.budget.consumed == before.budget.consumed.plus(
        RuntimeResourceAmount(tokens=4)
    )
    assert not restarted.recover_failed_branches(example.state, planning_policy())
    assert asyncio.run(restarted.execute(example.state)) == summary
    assert len(second.requests) == 2


@pytest.mark.parametrize("condition", ["unknown", "non_idempotent", "limit"])
def test_replan_rejects_unsafe_or_disabled_replacement(condition):
    example, executor, _, store, _, backend = _failed_execution(
        unknown=condition == "unknown",
        max_replans=0 if condition == "limit" else 1,
        idempotency=(
            IdempotencyMode.NON_IDEMPOTENT
            if condition == "non_idempotent"
            else IdempotencyMode.IDEMPOTENT
        ),
    )
    before = store.load(example.state.run_id)
    assert not executor.recover_failed_branches(example.state, planning_policy())
    after = store.load(example.state.run_id)
    assert after.dag == before.dag and after.budget == before.budget
    assert after.replan.slots_used == 0
    assert len(backend.requests) == 2
    assert any(t.status is TaskStatus.FAILED for t in after.task_states)


def test_replan_admits_remaining_execution_budget_before_replacing_dag():
    example, executor, _, store, _, _ = _failed_execution(
        budget=RuntimeResourceAmount(
            duration_milliseconds=5_000,
            tokens=350,
            cost_microunits=1_000,
            tool_calls=10,
        )
    )
    before = store.load(example.state.run_id)
    assert not executor.recover_failed_branches(example.state, planning_policy())
    after = store.load(example.state.run_id)
    assert after.dag == before.dag
    assert after.budget == before.budget
    assert any(
        e.event_type is TraceEventType.RUNTIME_REPLAN_REJECTED
        and e.attributes["reason"] == "insufficient_replacement_budget"
        for e in example.trace.read(example.state.run_id)
    )
