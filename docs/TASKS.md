# ResearchOS Agent Task Board

## Interactive source constraints

- DONE — Reproduced the missing source constraint from a Python documentation
  request. The interactive profile now enforces exact HTTPS hosts at ingestion,
  requests the same domains from Tavily and stops before synthesis on no matches.
  Four offline unittest cases passed. No additional paid runs. See ADR-0042.
- OPEN — Verify with live providers and evaluate support for individual claims
  separately from URL matching. The prior four third-party links are not evidence
  that the requested official-documentation constraint was satisfied.

## Local presentation

- Added a reproducible MOCK check for event replay, report consistency and
  read-only terminal resume. The explicit in-memory transport skips TCP.
  On Windows the handler run yielded 106 events. Browser access to the local
  port timed out. No live provider request was made.
- File exports open the embedded run. Use the studio to switch to the example.

- DONE — Added restart-safe history, explicit full workflow resume and
  claim-to-evidence inspection. Simulated loss after executor commit and
  recovered without increasing task or tool starts. 76 selected Python
  tests passed using the offline Windows loop harness, 21 Node tests passed,
  Ruff clean. Node tests also run locally. Archived final-28 resolves 13
  citation assignments to 10 distinct statements and 4 evidence revisions.
- NEXT — Browser acceptance and provider-backed validation remain separate.
  Interactive summary jobs have no recoverable full workflow checkpoint.

- DONE — Explicit interactive REAL profile, per-request CNY cap, one-use
  credentials or server environment, search summary synthesis and indexed
  citations. Offline transport and handler tests 13 passed, Node 18 passed,
  Ruff clean. JS read the Python-generated interactive fixture. Native UI
  and paid provider calls still require validation with configured keys.

- DONE — Local job submission, SSE with event IDs, terminal report retrieval,
  same-tab reconnect and a Windows launcher. 7 Python tests passed with the
  sandbox offline loop and in-memory HTTP transport, 17 Node tests passed.
  The mock report and 106 events loaded in the JS archive reader. Ruff passed.
- NEXT — Verify browser submission on a host with working loopback. Sandbox
  binding succeeded but browser access timed out. Paid execution untested.

- DONE — Add a read-only execution board with live directory polling and
  event-indexed replay. All 157 final-28 prefixes reconstructed. Node 16/16
  passed including simulated directory polling and DOM tests. JS syntax and
  Ruff passed. Native picker and visual browser verification still pending.

- DONE — Redesign the selection form, top navigation, archive dialog and
  report with inline source inspection and trace shortcuts. 13 Node tests
  passed including two simulated DOM interactions. JS syntax and Ruff passed.
  Native browser layout and responsive rendering remain unverified.

- DONE — Standalone SQLite/PostgreSQL constraint demo, read-only run import,
  layered tasks, evidence drill-down, trace filtering and Markdown download.
  Node tests 11 passed, JS syntax and Ruff passed. Exported final-28 locally
  and checked all inline citations resolve. Browser layout remains unverified.

## Portfolio acceptance follow-up

- DONE - Reconcile the historical final-28 REAL run with its archived manifest:
  all 16 listed files match their SHA-256 hashes and byte sizes; the pinned
  execution commit is an ancestor of the current release. Publish the bounded
  evidence and the distinction between structural and reference scores.
- DONE - Enforce the bundle cost ceiling, pre-admit entire benchmark batches,
  and require full pinned reservation for nonterminal REAL recovery. Four
  focused offline regression cases passed; current CLI also read and validated
  the archived final-28 run authorities. No paid calls were made.
- TODO - Restore the local Python 3.11/uv environment and rerun the complete
  offline suite; the migrated virtual environment points to a missing Python
  executable, and the offline cache did not contain all locked dependencies.
- DONE - Integrate bounded, deterministic failure-triggered replanning into
  the workflow. Replace only failed/blocked read-only research tasks, remap
  dependencies, preserve committed successful tasks and cumulative usage,
  revalidate the DAG, and commit the replacement plus retired-attempt lineage
  atomically. Offline REAL-composition regression reaches a verified report
  and completed evaluation after a failed branch; no paid calls were made.
- TODO - Validate the new replan branch with a separately approved REAL provider
  run and adequate reservation. Model-generated arbitrary replacement topology
  is outside the deterministic branch-recovery policy.
- TODO - Complete further REAL technical-selection or benchmark runs only under
  a separately approved, feasible provider reservation. No new paid run is
  necessary to reproduce the historical artifact audit.

## Phase 11 - REAL Evaluation & Quality

- DONE - Add fixed 12-case benchmark, config-only REAL bundle, admission
  checks, deterministic four-case ablations, and review contracts.
- DONE - Reuse REAL composition and Phase 7 artifact evaluation with offline
  regression coverage.
- DONE - Close Portfolio-v1 after three bounded REAL Planning smokes. The final
  smoke validated a three-task DAG but stopped before Agent/tool dispatch on a
  fixture-keyed execution-policy/dynamic-task-ID mismatch; the deterministic
  fix is regression-tested offline. No complete REAL case, Tavily, evidence,
  claim extraction, verification, or 12-case success is claimed; no further
  paid retries are authorized under the bounded portfolio budget.

Allowed states: **TODO**, **DOING**, **DONE**. A task becomes DONE only when its
acceptance criteria and required tests pass. This file tracks implementation,
not aspiration.

## Phase 0 — Architecture and minimal engineering skeleton

- DONE — Define project goals, non-goals, user flow, operating modes, output
  contract, and phase acceptance criteria.
- DONE — Define logical architecture, data flow, failure model, and component
  boundaries.
- DONE — Establish ADR baseline and evaluation framework without experimental
  claims.
- DONE — Create Python 3.11+ source-layout package and import test.
- DONE — Configure uv, Pydantic v2, pytest, and ruff.
- DONE — Verify `uv sync`, `uv run pytest`, and `uv run ruff check .`.

## Phase 1 — Domain contracts and RunManager lifecycle

- DONE — Define Pydantic contracts for configuration, modes, IDs, run state,
  budgets, errors, artifacts, and trace events.
- DONE — Decide and document the legal run-state transition table.
- DONE — Define `RunStore`, `Clock`, and trace sink interfaces.
- DONE — Implement and test an in-memory store and atomic filesystem store.
- DONE — Implement run create/load/transition/finalize/resume orchestration.
- DONE — Add offline tests for invalid transitions, corruption, redaction, and
  real-mode configuration failure.
- DONE — Harden create crash outcome reporting and persisted trace identity and
  redaction integrity checks.

## Phase 2 — Planner and validated task DAG

- DONE — Define perspective, task, dependency, policy, and DAG contracts.
- DONE — Implement DAG structural and policy validation.
- DONE — Define planner/model interfaces plus deterministic mock fixtures.
- DONE — Trace planning and bounded replan decisions.
- DONE — Harden graph-metric safety, request provenance, malformed-error
  sanitization, and explicit expected-output identity after PR review.

## Phase 3 — Durable asynchronous DAG runtime

- DONE — Implement deterministic ready-queue scheduling and concurrency limits.
- DONE — Implement attempts, retry/backoff, timeout, and explicit run
  cancellation.
- DONE — Implement `ALL_SUCCESS_REQUIRED` failure isolation and root-cause
  dependency blocking.
- DONE — Implement atomic checkpoint/resume, immutable trace outbox recovery,
  and two-level idempotency keys.
- DONE — Implement additive budget reservation, usage certainty, overrun
  handling, durable bounded replan requests, and trusted planner-lineage
  restoration.
- DONE — Add deterministic backend fixtures, fault-injection coverage, and a
  minimal Python 3.11 CI workflow.
- DONE — Harden runtime replan consumption after restart, completion-driven
  settlement, durable retry timing, full ready-budget scanning, strict runtime
  transitions, and timeout/cancellation terminal-cause consistency after PR
  audit.

## Phase 4 — Agent and tool adapters

- DONE — Define typed asynchronous Agent and Tool protocols, bounded
  `AgentRunner`, Phase 3 backend bridge, and default-deny capability registry.
- DONE — Add deterministic exact-fixture Agent and Tool adapters with
  controllable failure, cancellation, and non-return behavior.
- DONE — Add deterministic local BM25 retrieval and trusted-code bounded Python
  subprocess adapters with explicit artifact publication.
- DONE — Add browser/search typed contracts and generic offline Tool fixtures;
  real provider integration remains gated to Phase 9.
- DONE — Test authorization, independent Agent/Tool deadlines and cancellation,
  hard limits, stable operation identity, trace failures, artifacts, adapter
  mode validation, and no-fallback behavior.
- DONE — Complete the Phase 4 GitHub reference and independent test-coverage
  audits without expanding into Phase 5 or real providers.
- DONE — Harden in-flight Agent usage certainty, Tool result/provenance and
  observation bounds, streaming Python output limits, non-blocking bounded
  local retrieval, and final output media-type validation after PR audit.

## Phase 5 — Evidence Memory and Claim-Evidence Graph

- DONE — Define evidence, source, claim, edge, receipt, and immutable revision
  schemas with stable entity identity.
- DONE — Implement defensive in-memory and atomic deterministic JSONL snapshot
  stores, canonical hashing, deduplication, and revision semantics.
- DONE — Implement trusted Browser/Search/Local Retrieval extraction and ingest
  eligible successful observations before final Agent-result mapping.
- DONE — Implement typed claim-evidence relationships, bounded graph queries,
  tombstones, conflict-candidate detection, and structural citation integrity.
- DONE — Add Phase 5 persistence, idempotency, provenance, trace-failure,
  integration, staleness, and corruption tests plus GitHub reference review.
- DONE — Complete the Phase 5 semantic/test-coverage audit, current-valid
  conflict hardening, defensive snapshot validation, and failed-Agent
  observation retention checks.
- DONE — Harden PR #6 portability, conservative URL/text identity, citation
  source/content pinning, snapshot/receipt invariants, claim-create revision
  semantics, and deterministic backend ingestion ordering.

## Phase 6 — Synthesis and bounded verification

- DONE — Implement frozen, whole-item evidence-grounded synthesis contracts
  and deterministic mock adapter.
- DONE — Implement bounded Red, Blue, and Judge roles with stable structured
  identities, action validation, and derived structural support.
- DONE — Enforce rounds, claims, findings, evidence, bytes, hard limits,
  deadline, and cancellation without adding a second runtime or budget ledger.
- DONE — Publish authoritative verification JSON before deterministic Markdown,
  support zero-model-call replay, and preserve removed/unresolved claim state.
- DONE — Harden PR #7 current-valid edge semantics, Judge-owned finding
  dispositions, finding-bound Blue actions, citation completeness, reentrant
  coordination, authoritative round audit data, Markdown ownership, and
  committed-state error reporting.

## Phase 7 — Evaluation harness

- DONE — Add bounded, versioned evaluation datasets with canonical filesystem
  and in-memory loaders plus explicit reference levels and execution conditions.
- DONE — Implement read-only artifact freezing, fail-closed case/run binding,
  homogeneous SUT pins, and independent planning/execution/evidence/citation/
  verification recomputation.
- DONE — Add exact reference evaluators and the optional provider-independent,
  MOCK-only exact-fixture judge with a global invocation call bound.
- DONE — Persist typed metric-definition snapshots, case artifacts, and
  authority-last EvaluationRuns with separate semantic and physical hashes.
- DONE — Implement deterministic aggregation, definition-safe regression
  comparison, and provenance-preserving ablation validation.
- DONE — Cover replay, tamper detection, unavailable semantics, compatibility,
  model bounds, comparison thresholds, and Phase 2-6 regression behavior.
- DONE — Harden one-read corrupt artifact isolation, strict SUT provenance,
  Decimal metric semantics, bounded dispatch, independent current-edge/citation
  recomputation, canonical ablation identity, and immutable concurrent
  first-writer authorities.

## Phase 8 — Observability and resilience hardening

- DONE — Add a bounded durable verification-operation checkpoint with stable
  request proofs, validated response replay, UNKNOWN interruption semantics,
  and authority-first lifecycle reconciliation.
- DONE — Implement in-memory and filesystem operation stores with shared-lock
  in-process CAS, defensive validation, atomic replace, and typed corruption.
- DONE — Add descriptor-level local trace append-once, correlated observation
  envelopes, deterministic critical-outbox capacity, and independently rebuilt
  verification lineage.
- DONE — Add a nonblocking bounded optional exporter dispatcher with timeout,
  failure/backpressure isolation, local-only diagnostics, and no fallback.
- DONE — Cover model-call crash windows, response/authority replay, concurrent
  CAS and recovery attempts, legacy authority bootstrap, redaction, exporter
  isolation, cancellation/deadline, and complete Phase 1-7 regression.
- DONE — Harden immutable READY publication replay, hard-limit compatibility,
  verification generations/supersession, best-effort trace settlement, terminal
  outcomes, checkpoint byte ceilings, diagnostic thread isolation, SUPPORTS
  lineage, terminal Run replay, and recovery-event ordering.
- DONE — Enforce the Phase 3 terminal checkpoint gate, unknown provider
  transport outcomes, off-loop delivery-drop diagnostics, unresolved-generation
  exclusion, one-time predispatch terminals, and terminal trace taxonomy.
- DONE — Publish ADR-0024, Phase 8 design documentation, and the recovery
  runbook.

## Phase 9 — Real integrations and production readiness

- DONE — Implement Phase 9A immutable REAL composition, central Run mutation
  guard, process-local binding, bounded OpenAI-compatible transport, and
  DeepSeek Planning/Agent/Verification adapters with deterministic offline
  tests.
- DONE — Add Phase 9A optional dependency isolation, core/all-extras CI split,
  non-persistent environment/secret settings, and zero-cost/read-only doctor
  basics.
- DONE — Harden the DeepSeek V4 request profile, per-model pricing upper
  bounds and usage certainty, dispatch-time composition revalidation,
  retryability preservation, generic secret validation, and client close.
- DONE — Fail closed on non-stop provider completions, freeze adapter-owned
  pricing safety profiles, and enforce provider-call reservation compatibility
  at existing Run and Agent budget boundaries.
- DONE — Correct DeepSeek V4 reservation safety data to the reviewed 1M context,
  pin the 384K output maximum and USD billing currency, and reject currency or
  model-limit drift before dispatch.
- DONE — Implement Phase 9B REAL Tavily Search and bounded HTTP Browser behind
  run-bound capability composition, immediate dispatch authorization, repeated
  provider-reservation admission, and deterministic offline tests.
- DONE — Add Phase 9B SearchResult v2 provenance semantics, metadata-to-zero-
  Evidence enforcement, pinned DNS/peer Browser transport, manual redirects,
  bounded subprocess extraction, and zero-cost doctor checks.
- DONE — Freeze Browser special-use address semantics independently of Python
  runtime classification, and bind web-Agent total provider-call timeout to
  composition, reservation, and enforced transport behavior.
- DONE — Add one composition-frozen, read-only Zilliz Cloud Free BM25 retrieval
  capability with stored-content hash verification, no embedding provider, and
  Phase 3/5 integration (Phase 9C).
- DONE — Integrate an optional local-first OTLP/HTTP protobuf observability
  mirror with synchronous-safe bounded dispatch, deterministic projection,
  secret-safe transport, and offline tests (Phase 9D).
- DONE — Complete security, migration, end-to-end, and release gates: canonical
  DeepSeek public-origin admission, frozen schema-v1 compatibility corpus,
  deterministic filesystem lifecycle E2E, wheel-install CI, and an isolated
  operator-only REAL smoke workflow.
- DONE — Publish an actually generated schema-v1 deterministic semantic
  baseline, explicit NOT_MEASURED/UPPER_BOUND cost and limitation boundaries,
  and an operator runbook with offline release gates and protected REAL smoke
  procedures.

## Phase 10 — Durable end-to-end workflow

- DONE — Add `Phase10WorkflowProfileV1`, immutable planning-budget freeze at
  `PLANNING_STARTED`, validated execution-policy construction, and durable
  `WorkflowRuntimeHandoff` without changing Phase 1–9 authorities.
- DONE — Compose the existing lifecycle, checkpoint, Evidence, ClaimGraph,
  Claim Extraction, verification, and evaluation authorities through the
  filesystem-backed `WorkflowFactory` and `WorkflowCoordinator`.
- DONE — Publish explicit `phase10_mock@1` and `researchos run`, `resume`, and
  strictly read-only `inspect`. Fresh-process resume recovers supported
  nonterminal durable stages; terminal resume returns durable results without
  duplicate effects. REAL workflow execution remains fail-closed.
- DONE — Reconstruct `structural_selfcheck_v1` from persisted input and the
  pinned profile with the unchanged Phase 7 harness. It is structural-only,
  not benchmark, factual-quality, human, or Phase 11 evidence.
- DONE — Complete offline regression, schema-v1 baseline, build, and installed
  wheel MOCK run/inspect/resume validation without REAL/provider calls.

## Portfolio acceptance — 2026-12-24

The local acceptance results below cover this repository only.

- DONE — Validate persisted input and configuration before terminal replay or
  evaluation rebinding. Six new cases cover matching and mismatched requests.
  Nine selected Python suites passed (82 tests), as did 21 Node tests.
  Ruff check and format checks passed for the three touched Python files.
- OPEN — Verify full REAL from the UI under the approved cost limit. A
  lightweight interactive result does not satisfy this acceptance check.
