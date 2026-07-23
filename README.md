# RMBS Cash-Flow Modelling Prototype

A residential mortgage-backed securities (RMBS) cash-flow model: pool cash
flows, a tranche waterfall, and stress scenarios. Model exists in both Python
codespace and Excel workbook, with comparision across to validate.
This prototype aim to study and analyze how the mechanics by showing the waterfall process visually.

## What It Does

- Runs an independent Python v1 model (deterministic cash flows) and a v2
  model (delinquency states + OC/DQ trigger switching pro-rata to sequential).
- Simply changing pool or scenario parameters in Python can then regenerate the full Excel
  workbook (inputs, pool cash flows, tranche waterfall, integrity checks,
  compare-export sheet) automatically, no manual Excel building.
- Calibrates certain stress scenarios/parameters from public FRED (mortgage rate, unemployment)
  and FHFA (HPI) data.
- Compares the Excel workbook with the Python modelling implementations; Validation summary of waterfall procedual with pass/fail checks.

## Model Output

- [RMBS_write_up.pdf](RMBS_write_up.pdf) for the deal-structure diagram,
assumptions, calibration methodology, and limitations.

- [rmbs_model_20260720.xlsx](rmbs_model_20260720.xlsx): the generated Excel workbook, checked in as the output, 
inputs, pool cash flows, waterfall, and validation checks.

- `model/`: workbook builder, v1/v2 validators, Excel/Python reconciliation, one-command runner.

- `data_calibration/`: public-data (FRED/FHFA) pull and scenario calibration.

Engine-generated run folders (`.sandbox_runs/`, `data_calibration/runs/`) document local run progress and are gitignored.
