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
- Excel/Python reconciliation: the v1 deterministic engine is verified two
  independent ways (Excel formulas vs. a separately-written Python engine),
  agreeing to within 1e-6 across Base/Mild/Severe (measured max diff
  8.6e-7 on 2026-07-20, from floating-point accumulation over 360 months,
  not a logic error). v2 (delinquency + trigger) is internally self-consistent
  on each side but not cross-checked against Excel — see Scope below.
- Stress scenarios are calibrated from FRED/FHFA data as of 2026-07-20 (see
  [docs/DATA_CALIBRATION.md](docs/DATA_CALIBRATION.md)) — the macro stress
  levels are real, the sensitivity of CPR/CDR/severity to that stress is
  still a hand-set assumption.
- A sample generated workbook is checked in at
  [outputs/rmbs_model_20260720.xlsx](outputs/rmbs_model_20260720.xlsx) so the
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

- **Proven:** v1's cash-flow and waterfall math, checked two independent
  ways (Excel vs. a separately-written Python engine), to within 1e-6.
- **Not proven the same way:** v2's delinquency and trigger logic — internally
  consistent on each side, not cross-checked against Excel.
- **Not attempted:** loan-level data, legal/trust structure, regulatory
  capital, anything beyond one representative cohort.

Full list in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
