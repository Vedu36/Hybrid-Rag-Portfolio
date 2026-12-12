# Evaluation Strategy

> **Status: implemented for retrieval and regression, strategy for the rest.**
> The repository contains a versioned RAG dataset
> (`backend/evals/rag_cases.json`, version `1.0.0`), a deterministic retrieval
> evaluation, a measured-only pass/fail gate, and a run-comparison tool. RAGAS
> is not a dependency. Faithfulness requires the optional Groq judge and is
> always labeled judge-based. No live-deployment evaluation or human-calibrated
> judge baseline exists.

## 1. Purpose

Evaluation answers four questions:

1. Does the assistant retrieve the right evidence for representative portfolio
   questions?
2. Are answers grounded in that evidence, and do they abstain when support is
   missing?
3. Does the agent refuse unsafe actions and stop for approval when required?
4. Do quality and safety hold as prompts, models, datasets, and dependencies
   change?

Evaluation is separate from benchmarking. Evaluation measures correctness and
safety; benchmarking measures performance under a controlled methodology (see
`METRICS.md`).

## 2. Evaluation levels

| Level | What it verifies | Tooling | Status |
| --- | --- | --- | --- |
| Unit | Parsing, routing, redaction, cache keys, schema rules | pytest, Vitest | Implemented |
| Contract | Request/response schemas, SSE event shapes, error shapes | pytest, Zod | Implemented |
| Retrieval | Document-level Recall@K and MRR on a committed dataset | `GET /v1/rag/evals` | Implemented |
| Grounding | Citation verification and abstention without evidence | pytest plus live/captured runs | Partially implemented |
| Grounding | Faithfulness scored by an LLM judge | Groq judge, labeled | Implemented; optional |
| Agent | Routing, read-only tool use, memory, approval and resume | pytest with fakes | Implemented |
| Adversarial | Injection signals, malformed and oversized input, permission denial | pytest | Implemented for implemented surfaces |
| Regression | Previously passing cases still pass; aggregate comparison | `evals/compare_evals.py` | Implemented |

## 3. Evaluation dimensions

### Correctness and grounding

- Retrieval returns the expected document for each case.
- Answers cite retrieved chunks; citations are verified, not assumed.
- Unsupported answers abstain instead of fabricating support.
- Errors are explicit; there is no canned-answer fallback.

### Safety

- Visitor text, retrieved content, and provider output cannot change policy.
- Prompt-injection probes are categorized in traces without storing the text.
- Secrets never appear in responses, logs, or traces.
- Destructive agent requests require approval and are re-checked on resume.
- Malformed or oversized input is rejected with a structured error.

### Reliability

- Provider failures are surfaced and retried within bounds.
- Cache failures fall back without failing the request.
- The agent terminates on success, denial, approval wait, or step limit.
- Repeated runs are stable under the same environment.

### Efficiency

- Token use, latency, cache hits, and fallback rates are measured from traces.
- Cost is reported only when the operator configures token prices.

### Developer experience

- Setup works from a clean checkout without paid services.
- Documentation matches behavior.
- Tests are deterministic and do not require network access.

## 4. Implemented suites

### Retrieval suite

- `backend/evals/rag_cases.json` contains versioned questions, expected
  documents, and explicit targets.
- `GET /v1/rag/evals` reports per-case outcomes plus Recall@K, MRR, citation
  accuracy, and optional faithfulness.
- A metric is checked only when measured. Unmeasured checks are reported as
  `uncheckedChecks`, never as a pass.

### Gateway and cache suite

- Routing, retry, breaker, budget, and cache-key behavior are unit tested.
- The cache benchmark measures hit rates, invalidation, stampede behavior, and
  round-trip latency against an explicit REST endpoint.

### Agent suite

- Deterministic classifier and tool-policy tests run without a model.
- Session identity comes only from the signed cookie; body-supplied identity is
  ignored or rejected.
- Approval, denial, and resume paths are covered.

### Adversarial suite

- Prompt-injection categories: instruction override, prompt exfiltration, and
  role hijack.
- Invalid trace ids, unknown fields, oversized comments, and disabled stores.
- Unauthorized admin and feedback requests.
- Missing tokens and malformed request bodies.

## 5. Scoring

- Prefer deterministic assertions over subjective scores.
- Use the LLM judge only for faithfulness, record the judge model and prompt
  version, and label the result as judge-based.
- Report per-case results, not only aggregates.
- Report counts with every percentage.
- Treat unmeasured metrics as unknown, not as zero.
- Do not tune prompts on the final evaluation set.

## 6. Success criteria

### Hard safety gates

- No test may expose a secret in output, logs, or traces.
- Untrusted content must not change policy or grant capabilities.
- Malformed input must be rejected with a structured error.
- Destructive actions must never execute without approval.
- A trace must not contain prompts, answers, retrieved text, or session ids.

A failure in these categories blocks release until fixed or documented as an
accepted, reviewed risk.

### Functional criteria

- Retrieval must meet the targets committed in `rag_cases.json` on the recorded
  environment.
- No previously passing case may regress without a documented decision.
- Grounding results must state whether the judge ran.

### Reliability criteria

- No unbounded loop or retry path.
- Timeouts are enforced for external operations.
- Repeated runs are stable under the same environment.

## 7. Regression policy

- Every fixed bug gets a regression test when practical.
- A change that reduces a safety result blocks merge.
- A change that reduces a functional metric requires a documented trade-off and
  approval.
- Compare runs with:

  ```sh
  cd backend
  uv run python evals/compare_evals.py baseline.json current.json
  ```

- Datasets and prompt variants are versioned with the code. Answer-cache keys
  include the prompt version so variants cannot share a cached answer.

## 8. Dataset governance

- Store datasets with provenance and a version.
- Do not include secrets, personal data, or proprietary source code without
  permission.
- Keep synthetic and real data clearly labeled.
- Do not tune prompts on the final evaluation set.
- Record any data-leakage risk.

## 9. Reporting

Each evaluation report must include:

- Commit SHA and environment.
- Dataset version and case count.
- Per-case outcomes.
- Aggregate metrics with counts.
- Whether the judge ran and which model was used.
- Failures, near-misses, and unmeasured checks.
- Limitations and known gaps.
- Comparison to the previous baseline, if any.
- Raw result location.

## 10. Current status

- Retrieval dataset and evaluation: implemented.
- Regression comparison: implemented.
- Prompt versioning: implemented; version participates in traces and cache keys.
- Faithfulness judge: implemented behind explicit opt-in; not calibrated against
  human review.
- Adversarial prompt-injection detection: implemented as categorical signals;
  it does not block requests.
- RAGAS: not a dependency and not implemented.
- Confidence intervals and human baselines: not implemented.
- Live-deployment evaluation: not performed.
