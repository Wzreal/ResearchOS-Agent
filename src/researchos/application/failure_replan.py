"""Deterministic replacement of failed, read-only research branches."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from researchos.application.dag_validator import DAGValidator
from researchos.domain.contracts import OperatingMode, RunState
from researchos.domain.identity import stable_id
from researchos.domain.planning import (
    CandidatePlan,
    PlanningPolicy,
    PlanningRequest,
    RemainingBudget,
    TaskDAG,
)
from researchos.domain.runtime import (
    AttemptStatus,
    ExecutionPolicy,
    ExecutorStatus,
    IdempotencyMode,
    RuntimeCheckpoint,
    RuntimeResourceAmount,
    TaskRuntimeState,
    TaskStatus,
    UsageCertainty,
)


@dataclass(frozen=True)
class FailureReplan:
    dag: TaskDAG
    policy: ExecutionPolicy
    task_states: tuple[TaskRuntimeState, ...]
    replacements: dict[str, str]


def build_failure_replan(
    checkpoint: RuntimeCheckpoint,
    state: RunState,
    planning_policy: PlanningPolicy,
    *,
    now: datetime,
) -> tuple[FailureReplan | None, str]:
    """Keep succeeded tasks exact; replace failed work with fresh identities.

    No model/tool is invoked here. The caller commits the replacement and its
    lineage in one checkpoint CAS before any new attempt can be dispatched.
    """
    zero = RuntimeResourceAmount()
    if (
        checkpoint.executor_status is not ExecutorStatus.COMPLETED
        or checkpoint.replan.pending_request is not None
        or checkpoint.replan.slots_used >= checkpoint.replan.max_replans
        or checkpoint.cancellation_requested_at is not None
    ):
        return None, "replan_not_available"
    if (
        checkpoint.budget.breached
        or checkpoint.budget.reserved != zero
        or checkpoint.budget.uncertain_consumption != zero
        or any(
            attempt.usage_certainty is UsageCertainty.UNKNOWN
            or attempt.status in {AttemptStatus.INTERRUPTED, AttemptStatus.CANCELLED}
            for task in checkpoint.task_states
            for attempt in task.attempts
        )
    ):
        return None, "unsafe_prior_usage"
    if state.config.deadline is not None and now >= state.config.deadline:
        return None, "deadline_elapsed"

    states = {task.task_id: task for task in checkpoint.task_states}
    policies = {task.task_id: task for task in checkpoint.execution_policy.tasks}
    affected = {
        task.task_id
        for task in checkpoint.task_states
        if task.status in {TaskStatus.FAILED, TaskStatus.BLOCKED}
    }
    if not affected or any(
        task.status not in {TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.BLOCKED}
        for task in checkpoint.task_states
    ):
        return None, "no_recoverable_branch"

    read_only = {"web_search", "web_browser", "local_retrieval", "managed_retrieval"}
    if state.config.mode is OperatingMode.MOCK:
        read_only.update({"search", "read"})
    reservation = zero
    for task in checkpoint.dag.tasks:
        if task.task_id not in affected:
            continue
        policy = policies[task.task_id]
        if policy.idempotency is not IdempotencyMode.IDEMPOTENT or not set(
            task.required_capability_ids
        ).issubset(read_only):
            return None, "non_read_only_branch"
        reservation = reservation.plus(policy.reservation)
    if not reservation.fits_within(checkpoint.budget.available()):
        return None, "insufficient_replacement_budget"

    generation = checkpoint.replan.context.replan_count + 1
    identity = [checkpoint.run_id, checkpoint.dag_hash, generation]
    replacements = {
        task_id: stable_id("repair", [*identity, task_id])
        for task_id in sorted(affected)
    }
    plan_id = stable_id("plan", identity)
    candidate_tasks = []
    for task in checkpoint.dag.tasks:
        data = task.model_dump(mode="python", exclude={"schema_version"})
        if task.task_id in affected:
            data["task_id"] = replacements[task.task_id]
            data["dependencies"] = [
                {"task_id": replacements.get(dep.task_id, dep.task_id)}
                for dep in task.dependencies
            ]
            if states[task.task_id].status is TaskStatus.FAILED:
                suffix = (
                    "\nRecovery: the previous attempt failed. Seek alternative "
                    "sources or query terms within the same authorized tools; "
                    "do not repeat the failed retrieval strategy."
                    if task.required_capability_ids
                    else "\nRecovery: the previous attempt failed. Reconsider the "
                    "reasoning using available inputs and preserve the output contract."
                )
                if len(task.objective) + len(suffix) > 4_000:
                    return None, "recovery_objective_too_long"
                data["objective"] = task.objective + suffix
        candidate_tasks.append(data)

    candidate = CandidatePlan.model_validate(
        {
            "run_id": state.run_id,
            "plan_id": plan_id,
            "perspectives": [
                item.model_dump(mode="python", exclude={"schema_version"})
                for item in checkpoint.dag.perspectives
            ],
            "tasks": candidate_tasks,
            "planner_metadata": {
                "planning_model_id": "deterministic_failure_replan",
                "planner_id": "failure_replan",
                "planner_version": "1",
            },
        }
    )
    # Revalidate the entire active graph, including already completed work.
    # Only replacement attempts consume the *remaining* execution budget.
    request = PlanningRequest(
        request_id=stable_id("preq", identity),
        run_id=state.run_id,
        run_revision=state.revision,
        plan_id=plan_id,
        query=state.input_snapshot.query,
        source_policy_id=state.config.source_policy_id,
        output_format=state.config.output_format,
        requested_at=now,
        allowed_capability_ids=state.config.allowed_capability_ids,
        remaining_budget=RemainingBudget.model_validate(
            checkpoint.budget.limits.model_dump()
        ),
        policy=planning_policy,
        replan_count=generation,
        reason_code="failed_research_branch",
        reason="Replace failed or blocked read-only tasks while preserving successes.",
    )
    validator = DAGValidator()
    validation = validator.validate(candidate, request, "deterministic_failure_replan")
    if not validation.valid:
        return None, "replacement_dag_invalid"
    dag = validator.build_dag(
        candidate,
        request,
        validation,
        dag_id=stable_id("dag", identity),
        created_at=now,
    )
    original = {task.task_id: task for task in checkpoint.dag.tasks}
    if any(
        task != original[task.task_id]
        for task in dag.tasks
        if task.task_id not in replacements.values()
    ):
        return None, "completed_task_changed"
    policy = ExecutionPolicy(
        max_concurrency=checkpoint.execution_policy.max_concurrency,
        max_replans=checkpoint.execution_policy.max_replans,
        tasks=tuple(
            sorted(
                (
                    item.model_copy(
                        update={"task_id": replacements.get(item.task_id, item.task_id)}
                    )
                    for item in checkpoint.execution_policy.tasks
                ),
                key=lambda item: item.task_id,
            )
        ),
    )
    return FailureReplan(
        dag=dag,
        policy=policy,
        task_states=tuple(
            states[task.task_id]
            if task.task_id in states
            else TaskRuntimeState(task_id=task.task_id)
            for task in dag.tasks
        ),
        replacements=replacements,
    ), "applied"
