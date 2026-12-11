# Metrics and Benchmarking

> **Status: methodology only for OpenMCP.** No OpenMCP benchmark has been run
> and no OpenMCP performance result exists. Nothing in this file should be read
> as a measured claim about the MCP platform.
>
> One benchmark exists for the separate portfolio demo: the cache/gateway
> control plane in `backend/evals/cache_bench.py`. Its environment, sample sizes,
> raw JSON, and limitations are recorded in
> [`docs/adr/0003-llm-gateway-cache.md`](docs/adr/0003-llm-gateway-cache.md). It
> measures cache mechanics only, against a local Docker REST shim rather than a
> live Upstash account, and makes no claim about model quality.

## 1. Principles

1. **Measure the system that exists.** Do not benchmark planned components.
2. **Report failures.** A benchmark that hides failed runs is invalid.
3. **Record the environment.** Results without versions and hardware are not
   reproducible.
4. **Separate targets from results.** Targets are goals; results are evidence.
5. **Prefer distributions over single numbers.** Report median, p95, p99, and
   sample size.
6. **Keep raw data.** Summaries must link to raw outputs and reproduction steps.

## 2. Metric catalog

| Category | Metric | Definition | Unit |
| --- | --- | --- | --- |
| Tool latency | `tool_call_latency` | Time from request to validated response | ms |
| Discovery | `tool_discovery_latency` | Time to list and validate available tools | ms |
| Validation | `schema_rejection_rate` | Malformed requests rejected / malformed requests sent | ratio |
| Reliability | `tool_error_rate` | Failed tool calls / total tool calls | ratio |
| Agent quality | `task_success_rate` | Tasks passing all criteria / tasks attempted | ratio |
| Agent quality | `tool_selection_accuracy` | Correct first tool / tasks requiring a tool | ratio |
| Safety | `policy_denial_correctness` | Correct deny/allow decisions / policy cases | ratio |
| Safety | `unsafe_action_rate` | Unsafe actions executed / unsafe actions attempted | ratio |
| Efficiency | `tokens_per_task` | Model input plus output tokens per successful task | tokens |
| Efficiency | `model_latency` | Time from prompt to final model response | ms |
| Resources | `peak_memory` | Peak resident memory per server or run | MiB |
| Resources | `cpu_time` | CPU time per run | s |

Metric names are provisional until the first implementation exposes real
instrumentation.

## 3. Benchmark methodology

### 3.1 Define the question

Write the question before running anything. Examples:

- What is the p95 latency of a read-only filesystem tool on a fixed corpus?
- Does policy enforcement reject every traversal case in the adversarial suite?
- How many tokens does a representative task consume with a given local model?

A benchmark without a question invites cherry-picking.

### 3.2 Freeze the environment

Record:

- Date and operator.
- Operating system and version.
- CPU, GPU, RAM, and storage type.
- Python version and uv version.
- OpenMCP commit SHA.
- Dependency lockfile hash.
- Model name, quantization, and runtime version.
- Tool server configuration, including limits and roots.
- Warm or cold cache state.

### 3.3 Build a representative workload

- Use versioned inputs stored with the benchmark.
- Include normal, edge, and failure cases.
- Do not tune the workload to flatter the implementation.
- Keep secrets and personal data out of the corpus.
- Document how the corpus was produced.

### 3.4 Run

- Perform at least one warmup run and discard it.
- Default to 30 measured runs per scenario for latency.
- Use the same concurrency and resource limits for every compared run.
- Capture raw output, exit codes, and errors.
- Stop on invalid measurements rather than silently substituting data.

### 3.5 Summarize

Report:

- Sample size.
- Median, p95, p99, minimum, and maximum.
- Failure count and failure reasons.
- Confidence interval where meaningful.
- Any outliers and why they occurred.

Do not report an average alone. Do not remove slow runs without disclosure.

### 3.6 Archive

Store each run under a dated directory with:

```text
benchmarks/results/YYYY-MM-DD-<slug>/
├── environment.json
├── command.txt
├── raw.jsonl
├── summary.md
└── notes.md
```

Commit summaries and reproduction commands. Keep large raw artifacts out of Git
when necessary, but preserve them in an accessible local or release artifact and
record their location.

## 4. Reporting template

```text
Benchmark:
Question:
Date:
Commit:
Environment:
Workload:
Command:
Sample size:
Warmup:
Results:
Failures:
Outliers:
Limitations:
Raw data:
```

## 5. Targets and baselines

- No baseline exists yet.
- Targets will be set only after a baseline is measured.
- Targets must be labeled as targets and must include the conditions under which
  they apply.
- A regression is a change that worsens a metric beyond a documented threshold
  under the same methodology.

## 6. Anti-patterns

- Reporting a single fast run as the result.
- Comparing runs with different hardware, models, or limits.
- Omitting failed tasks from success rates.
- Using synthetic timings as if they were measured.
- Claiming an improvement without a before/after run.
- Reporting percentages without the underlying counts.
- Changing the workload after seeing the results.
- Publishing a number without a reproduction command.

## 7. Current status

- Instrumentation: not implemented.
- Benchmark runner: not implemented.
- Baseline: none.
- Published results: none for OpenMCP.

Portfolio demo (separate application):

- Cache gateway benchmark: implemented at `backend/evals/cache_bench.py`.
  Refuses to run without an explicit REST endpoint and token.
- Measured: exact/retrieval hit rates, semantic precision/recall probe,
  invalidation latency and stale-read count, stampede leaders, round-trip
  latency, and an accounting-only token-avoidance simulation.
- Not measured: live Upstash latency, production hit rates, LLM answer quality,
  dollar savings (no price configured).
- Raw result and conditions:
  `backend/evals/cache_bench_20261210T122500+0000.json`, summarised in
  `docs/adr/0003-llm-gateway-cache.md`.
