# ResearchOS Agent

### 离线验收

在仓库根目录运行 `uv sync --frozen --group dev`。以下命令使用固定资料，
无需供应商密钥。每次运行都写入新的 `outputs/check-*` 目录。

```powershell
uv run python -m scripts.verify_demo
uv run python -m scripts.verify_demo --in-memory
```

首条命令通过本机 HTTP 端口提交任务。第二条把 HTTP 字节流直接交给同一处理器，
适用于只验证服务端逻辑的情况。两者都检查 SSE 续传、报告落盘、检查点和终态恢复。
用 Node.js 22 或更高版本执行 `node web/export.cjs "报告所在目录"`，
打开 `outputs/ResearchOS.html` 即可查看此次运行的回放。

### 前后端联调

**跨重启恢复**：使用同一个运行目录启动服务，在「运行归档」中查看已完成
报告或手动恢复中断的完整工作流。恢复会复用原运行 ID 和持久化状态，
不重新提交问题。已终止任务不能恢复，完整 REAL 需要重新提供符合原
配置的单次服务端授权。轻量联网调研仅支持读取已完成报告，不会自动补发请求。
同一输出目录请只运行一个服务进程。

**引用检查**：在完整工作流的「引用证据」中查看主张、关系和对应的证据版本。
归档包含 claims.jsonl 时核对关联记录，并重新计算被引用正文的 SHA-256。
这些检查用于发现文件错配或内容变化，不能证明事实正确或文件来源可信。

在仓库根目录运行
`uv run python -m researchos.web --open-browser`，保持终端打开。
服务只监听 http://127.0.0.1:8765 。打开「新建调研」，输入问题并点击
「启动 Agent」。默认 MOCK 运行真实的工作流代码，外部依赖使用固定测试资料，
报告不回答任意新问题。执行看板通过 SSE 接收已持久化事件，完成时自动打开
经过摘要校验的报告。关闭看板不取消任务。运行文件位于 `outputs/web/`。

**网页联网调研**：关闭旧服务后运行 `uv run python -m researchos.web --open-browser --interactive-real`。
在「新建调研」选择「REAL · 联网调研」，填写问题、预算与两项 API Key。
也可在启动前配置 `RESEARCHOS_DEEPSEEK_API_KEY` 和
`RESEARCHOS_TAVILY_API_KEY`。仅在可信本机使用，不要把密钥写入问题。
确认才会发出请求。问题和摘要会发送至 DeepSeek，检索词发送至 Tavily。
网页模式使用检索摘要、引用编号校验与独立归档，不运行 Phase 11 红蓝核验。

单次预算范围为 0.32–2.00 元。规划预留 6 分，每次基础检索 10 分，
汇总 16 分，最多三次检索。按请求前预留控制，不是供应商账单硬限额。
按每百万输入/输出 4/16 元、UTF-8 字节数加 2048 个包装 token 和
每个 Tavily credit 0.10 元保守估算。价格、汇率或服务条款变更需复核。
网络失败不重试，已发送的请求仍可能收费。

**基准版 REAL** 默认关闭。只有操作者通过服务启动参数同时指定
`--bundle-path`、`--expected-commit-sha`、`--approved-cost-microunits`
和 `--acknowledge-real` 才允许一次基准版 REAL 提交，失败也消耗本次授权。
金额单位是配置的美元微单位，不是人民币。仍需满足原有工作树、预算、
依赖和凭据要求。仅用于可信单用户本机环境，不可对外代理。
直接打开 HTML 文件只使用静态演示和回放功能。

### 本地演示

打开带归档的 `outputs/ResearchOS.html`，点击「执行看板」→「播放」。
拖动滑块或点击阶段跳转，观察并行任务、工具成功次数、证据入库与主张创建。
回放按事件顺序加速，时间显示相对首条事件的累计时长。点击「查看报告」
会打开完整归档，即使回放还没结束。

在支持目录选择的桌面浏览器中，点击「连接运行目录」，选择正在运行且已有
`run_state.json` 和 `trace.jsonl` 的单个目录。看板每两秒只读刷新，
成功完成后尝试加载报告。文件上限为每个 16 MiB。关闭看板停止监听，
后台运行不受影响。前端不会启动新的调研或调用付费接口。

直接打开 `web/index.html`。选择单机本地与可排队写入，再切换至多主机直连，
查看 SQLite 与 PostgreSQL 的建议如何变化。此示例仅按预置资料和约束推导。
选择「导入运行目录」并指定可信的单个 `run_*` 文件夹，可查看已完成任务的
分层 DAG、引用原文、核验记录和 Markdown。数据仅保存在当前页面内存。

使用 Node.js 22+ 在仓库根目录执行 `node web/export.cjs "运行目录路径"`，
可生成内嵌该次运行的 `outputs/ResearchOS.html`，再次执行会覆盖此文件。
其中包含问题、报告、任务、事件摘要和被引用的原文，请勿直接公开。
点击正文编号可在资料栏查看来源，顶部「运行归档」可切换到已导入的报告。
执行 `node --test web/model.test.cjs web/ui.test.cjs` 检查离线逻辑和交互。

ResearchOS Agent is a recoverable, verifiable multi-agent system for
complex, long-running deep-research tasks.

The project has completed Phases 0-10 and Phase 9A-9D plus release gates. It includes durable planning
and DAG execution, Agent/Tool adapters, Evidence and Claim authorities, bounded
verification, evaluation, resilience hardening, and an immutable REAL provider
composition boundary with DeepSeek Planning/Agent/Verification adapters.
Published deterministic baseline evidence, cost semantics, limitations, and
operator procedures are available in [Results](docs/RESULTS.md) and the
[Operator Runbook](docs/OPERATOR_RUNBOOK.md).

## Technical direction

- Durable DAG execution with checkpoint/resume and bounded resources
- Claim-level evidence provenance and conflict-aware verification
- Reproducible retrieval, trajectory, and report evaluation
- Explicit mock and real modes with no silent fallback
- Structured traces for important runtime state changes

See [Project Specification](docs/PROJECT_SPEC.md),
[Architecture](docs/ARCHITECTURE.md), [Task Board](docs/TASKS.md),
[Architecture Decisions](docs/DECISIONS.md), and
[Evaluation Plan](docs/EVALUATION.md).

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)

## Setup and verification

```shell
uv sync
uv run pytest
uv run ruff check .
```

The normal test suite is offline and cannot make paid provider calls. The
separate `REAL smoke` GitHub workflow is manual-only, accepts only `main`,
requires an explicit paid-call acknowledgement, and runs in
the protected `researchos-real-smoke` Environment. Environment reviewers and
deployment-branch protection remain repository operator prerequisites.

## Import

```python
import researchos

print(researchos.__version__)
```

Mock mode remains explicit and deterministic. REAL mode requires an injected
Phase 9A integration guard, immutable `real_composition.json`, process-local
adapter binding, and credentials supplied outside durable artifacts. The
default `RunManager` still rejects unconfigured REAL mode and never falls back
to MOCK.

Phase 10 exposes an explicit offline workflow:

```shell
researchos run "question" --mode mock
researchos inspect <run_id>
researchos resume <run_id>
```

`run` delegates to the filesystem-backed `WorkflowFactory` and
`WorkflowCoordinator`, pinning `phase10_mock@1` and a
`Phase10WorkflowProfileV1`. Resume reconstructs a fresh factory from durable
authorities and fails closed on a profile mismatch; inspect is strictly
read-only. Terminal resume is idempotent, while nonterminal resume rebuilds a
fresh filesystem-backed factory and continues solely from persisted authorities.
`--mode real` remains fail-closed without explicit Phase 10 REAL
configuration and never falls back to MOCK. `structural_selfcheck_v1` is a
deterministic structural self-check, not benchmark, factual-quality, human, or
Phase 11 evaluation evidence.

Phase 11 adds an operator-only REAL benchmark path. It requires an explicit
versioned bundle, exact checked-out commit, clean tree, approved ref,
`--acknowledge-real`, and explicit `--approved-cost-microunits`; USD 50 is a
hard ceiling, not spending approval. A later archived REAL run completed one
case (`p11_citation_chain`) on an ancestor of the current release: three tasks,
three Tavily searches, five browser fetches, claim extraction, four
verification model calls, and a cited report. See the historical evidence and
its limitations in [Results](docs/RESULTS.md). This is one end-to-end
observation, not a 12-case benchmark or factual-quality guarantee. Ordinary
tests never invoke a provider. Every new paid run or nonterminal resume must
fit the independently approved and bundle-pinned reservation limits.

Workflow-level failure replanning is now opt-in through the pinned profile's
`execution.max_replans`. It deterministically replaces failed/blocked
read-only research branches and remaps their dependencies while retaining
successful tasks and the cumulative budget. The DAG replacement and its trace
lineage are committed before dispatch; the repair itself needs no additional
planning-model call. A zero replan limit preserves existing profile behavior.
See [Results](docs/RESULTS.md) for offline validation and its limits.

## Repository layout

```text
docs/             Project design, task board, ADRs, and evaluation plan
src/researchos/   Python package
tests/            Offline automated tests
examples/         Runnable examples added with implemented phases
outputs/          Generated run artifacts (ignored by Git)
```

Configuration names are documented in `.env.example`. Do not commit secrets or
generated output artifacts.
