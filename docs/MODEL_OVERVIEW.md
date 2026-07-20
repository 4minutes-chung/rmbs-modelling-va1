# Model Overview

This project is a simplified RMBS cash-flow and validation package. It is meant
to show how the model is structured, tested, and reconciled, not to serve as a
production rating, pricing, or investment model.

## Deal Structure (Cash Waterfall)

This is the core of the model: each month, pool cash flow splits into interest,
principal, and loss, and each stream flows through the tranches in a different
order. Interest and principal protect Class A first; loss hits Equity first.

```mermaid
flowchart TD
    POOL["Mortgage Pool<br/>1,000 loans, $300M<br/>scheduled P&I + prepay (CPR) + default (CDR)"]

    POOL --> INT["Interest Available<br/>pool interest minus servicing fee"]
    POOL --> PRIN["Principal Available<br/>scheduled + prepay + recovered default principal"]
    POOL --> LOSS["Realized Loss<br/>defaulted balance x severity"]

    INT -->|"1st priority"| A["Class A — 80%<br/>senior"]
    INT -->|"2nd priority"| B["Class B — 15%<br/>mezzanine"]
    INT -->|"residual"| EQ["Equity — 5%<br/>first-loss"]

    PRIN -->|"pays down first"| A
    A -->|"once A is retired"| B
    B -->|"once B is retired"| EQ

    LOSS -->|"absorbed first"| EQ
    LOSS -->|"then, if Equity exhausted"| B
    LOSS -->|"last, senior protected"| A
```

v2 adds a delinquency layer in front of this: loans roll Current -> DQ30 -> DQ60
-> Default (with cure paths back), and an OC/DQ trigger can switch the principal
waterfall from pro-rata to fully sequential once losses or delinquency cross a
threshold. See `model/delinquency_trigger_model.py`.

## Validation Pipeline

```text
Scenario assumptions
        |
        v
Python workbook builder ---> Excel workbook output
        |
        v
Python v1 cash-flow validator
        |
        v
Python v2 delinquency and trigger validator
        |
        v
Excel vs Python reconciliation
        |
        v
Local validation checklist and evidence artifacts
```

## Core Components

| Area | Files | Purpose |
|---|---|---|
| Workbook generation | `model/build_workbook.py` | Builds the Excel model with inputs, pool cash flows, waterfall, checks, and compare export. |
| v1 validation | `model/validate_cashflows.py` | Reproduces the deterministic pool and waterfall logic outside Excel. |
| v2 validation | `model/delinquency_trigger_model.py` | Adds delinquency states and simplified trigger behavior. |
| Reconciliation | `model/compare_excel_python.py` | Compares Excel-exported monthly rows against Python outputs. |
| One-command run | `model/run_validation.py` | Builds workbook, runs validators, runs reconciliation when exports exist, and writes a plain PASS/FAIL/NOT_RUN checklist. |
| Public calibration | `data_calibration/` | Uses public FRED and FHFA data to produce calibrated scenario assumptions. |

## Running the Model

Quick check (no Excel required):

```bash
python3 model/run_validation.py --run-id quick_check
```

Full run with public-data calibrated scenarios:

```bash
python3 model/run_validation.py \
  --scenario-config data_calibration/config/scenarios_calibrated.yaml \
  --output-root data_calibration/runs \
  --run-id quick_realdata
```

Unit tests:

```bash
python3 -m unittest discover -s tests
```

Excel/Python reconciliation (macOS with Microsoft Excel installed; drives Excel
via AppleScript to recalc each scenario and export `CompareExport`, then diffs
against the Python v1 model):

```bash
python3 model/run_validation.py --automate-excel --run-id excel_compare_check
```

Same, with calibrated scenarios:

```bash
python3 model/run_validation.py \
  --automate-excel \
  --scenario-config data_calibration/config/scenarios_calibrated.yaml \
  --output-root data_calibration/runs \
  --run-id excel_compare_realdata
```

Each run writes a timestamped folder with logs, v1/v2 outputs, compare
artifacts, and a `validation_checklist.md`/`.json` — a plain PASS/FAIL/NOT_RUN
list of independent checks, no weighted score or letter grade. Run folders are
local evidence artifacts and are intentionally gitignored.

## Ownership Boundary

This packaged version is the active project. Legacy `vA` and `vA_1` bundles are
kept only as local reference material. They should not be treated as parallel
active versions or as part of the public repo surface.

## What To Say

Plain version:

> This is an RMBS cash-flow model with tranche waterfalls, stress scenarios,
> validation checks, public-data scenario calibration, and Excel/Python
> reconciliation for the v1 deterministic engine (v2's delinquency and
> trigger logic is internally self-consistency-checked on each side, not
> cross-reconciled against Excel).

Do not describe it as a production credit engine, rating model, or investment
model.
