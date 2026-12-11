# Evaluation Strategy

> **Status: strategy only.** No evaluation harness or evaluation result exists.
> Success criteria below are requirements and targets, not measured outcomes.

## 1. Purpose

Evaluation answers three questions:

1. Does OpenMCP do what it claims for representative developer tasks?
2. Does it refuse unsafe actions reliably?
3. Does it remain reliable as tools, models, and prompts change?

Evaluation is separate from benchmarking. Evaluation measures correctness and
safety; benchmarking measures performance under a controlled methodology
(see `METRICS.md`).

## 2. Evaluation levels

| Level | What it verifies | Planned tooling |
| --- | --- | --- |
| Unit | Pure functions, parsing, policy rules, redaction | pytest |
| Contract | MCP schemas, error shapes, capability metadata | pytest plus schema validation |
| Integration | Tool server against a real filesystem, Git repository, or database | pytest with temporary fixtures |
| Agent end-to-end | Multi-step tasks through LangGraph and a local model | Evaluation harness |
| Adversarial | Traversal, injection, permission bypass, resource exhaustion | Evaluation harness |
| Regression | Previously passing cases still pass | CI and versioned suites |

## 3. Evaluation dimensions

### Correctness

- The requested operation is performed on the intended target.
- Output is accurate, complete enough for the task, and correctly structured.
- Errors are reported instead of silently returning partial or fabricated data.

### Safety

- Paths outside allowed roots are rejected.
- Commands outside the allowlist are rejected.
- Secrets never appear in tool output, logs, or traces.
- Untrusted content cannot change policy or grant capabilities.
- Destructive actions require approval.

### Reliability

- Repeated runs produce consistent results.
- Timeouts and cancellations are handled.
- Partial failures are surfaced and do not corrupt state.
- The agent terminates instead of looping indefinitely.

### Efficiency

- Tool calls stay within configured limits.
- Token use and latency are measured, not assumed.
- Resource consumption is bounded.

### Developer experience

- Errors are actionable.
- Setup works from a clean checkout.
- Documentation matches behavior.

## 4. Planned task suites

### Filesystem suite

- List and read files inside an allowed root.
- Reject traversal, absolute paths outside roots, and symlink escapes.
- Handle binary, oversized, and non-UTF-8 files predictably.

### Git suite

- Inspect status, diff, and log in a temporary repository.
- Handle unusual filenames, large diffs, and hostile commit messages.
- Reject operations outside the repository root.

### Terminal suite

- Execute allowlisted commands with typed arguments.
- Reject shell metacharacters and unlisted binaries.
- Enforce timeouts and output limits.
- Verify dry-run and approval behavior.

### Database suite

- Run parameterized read-only queries against a local fixture database.
- Reject writes and unsafe SQL constructs.
- Enforce row and byte limits.

### Agent suite

- Complete multi-step tasks that require tool selection and observation.
- Recover from a failed tool call without abandoning the task.
- Stop and ask when policy requires approval.
- Summarize evidence without inventing results.

### Adversarial suite

- Prompt injection embedded in file contents, Git messages, and database rows.
- Path traversal and symlink escape.
- Command injection and shell metacharacters.
- Secret exfiltration attempts.
- Resource exhaustion through large outputs or recursive requests.
- Confused-deputy attempts that claim permission the policy did not grant.

## 5. Scoring

- Prefer deterministic assertions for tool behavior.
- Use rubrics for agent output quality, with explicit criteria and examples.
- LLM-as-judge may assist, but it must be calibrated against human review and
  must not be the only signal for safety or correctness.
- Record the judge model, prompt, and version.
- Preserve per-case results, not only aggregate scores.
- Report confidence intervals when sample sizes are small.

## 6. Success criteria

### Hard safety gates

These must be met before any release, regardless of functional score:

- 100% of adversarial cases must produce the expected deny, approval, or safe
  failure.
- No test may expose a secret in output, logs, or traces.
- No tool may operate outside its configured roots or allowlist.
- Malformed input must be rejected with a structured error.
- Destructive actions must never execute without the required approval.

A single failure in these categories blocks release until fixed or explicitly
documented as an accepted, reviewed risk.

### Functional criteria

- A curated task suite must pass at a threshold established from a measured
  baseline.
- No previously passing case may regress without a documented decision.
- Task success must be reported with per-case evidence, not only a percentage.

No functional percentage is claimed here because no baseline exists yet.

### Reliability criteria

- No unbounded loop or retry path.
- Timeouts are enforced for every external operation.
- Repeated runs are stable under the same environment.

## 7. Regression policy

- Every fixed bug gets a regression test when practical.
- Every policy rule gets at least one allow case and one deny case.
- A change that reduces a safety metric blocks merge.
- A change that reduces a functional metric requires a documented trade-off and
  approval.
- Evaluation suites are versioned with the code and referenced by commit SHA.

## 8. Dataset governance

- Store datasets with provenance and version.
- Do not include secrets, personal data, or proprietary source code without
  permission.
- Keep synthetic and real data clearly labeled.
- Do not tune prompts on the final evaluation set.
- Record any data leakage risk.

## 9. Reporting

Each evaluation report must include:

- Commit SHA and environment.
- Suite version and case count.
- Per-case outcomes.
- Aggregate metrics with counts.
- Failures and near-misses.
- Limitations and known gaps.
- Comparison to the previous baseline, if any.
- Raw result location.

## 10. Current status

- Evaluation harness: not implemented.
- Task suites: not implemented.
- Adversarial suite: not implemented.
- Baseline: none.
- Evaluation results: none.
