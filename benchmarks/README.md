# Benchmarks

> **Status: workspace only.** No benchmark has been run and no result exists.

This directory will hold benchmark definitions, runners, and dated result
archives. The methodology is defined in [METRICS.md](../METRICS.md).

## Planned layout

```text
benchmarks/
├── README.md
├── configs/              # Workload and environment definitions
├── scripts/              # Reproduction and analysis scripts
└── results/
    └── YYYY-MM-DD-slug/
        ├── environment.json
        ├── command.txt
        ├── raw.jsonl
        ├── summary.md
        └── notes.md
```

## Rules

- Every result must link to a reproduction command and environment record.
- Report failed runs and outliers.
- Raw artifacts matching `raw.*` and `*.jsonl` are ignored by default; commit
  summaries and environment records instead.
- Do not commit large raw artifacts when a release artifact or documented local
  location is more appropriate.
- Do not present illustrative or synthetic data as measured data.
- No benchmark may target functionality that is not implemented.
