# RMBS Cash-Flow Prototype

A residential mortgage-backed securities (RMBS) cash-flow model: pool cash
flows, a tranche waterfall, stress scenarios, and an independent Python
reconciliation of the Excel workbook. Intentionally simplified — not a
rating-agency model or a production credit engine.

## What It Does

- Builds an Excel workbook: inputs, pool cash flows, tranche waterfall,
  integrity checks, and a compare-export sheet.
- Runs an independent Python v1 model (deterministic cash flows) and a v2
  model (delinquency states + OC/DQ trigger switching pro-rata to sequential).
- Calibrates stress scenarios from public FRED (mortgage rate, unemployment)
  and FHFA (HPI) data.
- Reconciles the Excel workbook against the Python models and produces a
  scored validation run.

See [docs/MODEL_OVERVIEW.md](docs/MODEL_OVERVIEW.md) for the deal-structure
diagram, component map, and full run commands.

## Status

- Unit tests: 3/3 passing.
- Excel/Python reconciliation: full run scores 100/100 (`Excellence` grade,
  no core blockers) — all cash, loss, and delinquency identities close within
  tolerance across Base/Mild/Severe scenarios.
- A sample generated workbook is checked in at
  [outputs/rmbs_model_20260615.xlsx](outputs/rmbs_model_20260615.xlsx) so the
  output can be inspected without running anything.

## Repository Layout

- `model/` — workbook builder, v1/v2 validators, Excel/Python reconciliation,
  one-command runner.
- `data_calibration/` — public-data (FRED/FHFA) pull and scenario calibration.
- `docs/` — model overview, assumptions, limitations.
- `outputs/` — sample workbook.
- `tests/` — invariant tests.

Generated run folders (`.sandbox_runs/`, `data_calibration/runs/`) are local
evidence and are gitignored.

## Scope

This is a transparent modeling exercise, not an institutional model. Gaps are
documented in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
