# Data Calibration

How `data_calibration/` turns public FRED/FHFA data into the model's scenario
assumptions. Paths below are relative to `data_calibration/`.

## Sources

- FRED 30-year mortgage rate (`MORTGAGE30US`): https://fred.stlouisfed.org/series/MORTGAGE30US
- FRED unemployment rate (`UNRATE`): https://fred.stlouisfed.org/series/UNRATE
- FHFA monthly HPI, US purchase-only, seasonally adjusted: https://www.fhfa.gov/hpi/download/monthly/hpi_master.csv

Pull timestamps are recorded in `data/raw/fred/fred_pull_metadata.json` and
`data/raw/fhfa/fhfa_pull_metadata.json`.

## Pipeline

1. `scripts/01_pull_fred.py` — downloads `MORTGAGE30US` and `UNRATE`.
2. `scripts/02_pull_fhfa.py` — downloads `hpi_master.csv`.
3. `scripts/03_prepare_panel.py` — builds one monthly panel: mortgage rate and
   unemployment averaged to monthly, HPI filtered to US/monthly/purchase-only/
   seasonally-adjusted, `hpi_yoy = hpi_index_t / hpi_index_(t-12) - 1`.
4. `scripts/04_calibrate_assumptions.py` — converts the panel into scenario
   assumptions (below).

## Calibration Formula

```
param = clamp(base_param + sum_i(beta_i * feature_i), lower_bound, upper_bound)
```

where the macro features are each scenario's deviation from Base:
`mortgage_rate_pp`, `unemployment_rate_pp`, `hpi_yoy_pp`.

**What is actually calibrated to real data:** the macro stress levels
themselves. Each scenario (Base/Mild/Severe) is anchored to a percentile of
the trailing macro history (`config/calibration_rules.yaml:
percentile_targets`) — e.g. Severe = 90th percentile unemployment over the
trailing window.

**What is assumed, not fit:** `base_param` and `beta_i` (the sensitivities
translating macro stress into `cpr_annual`/`cdr_annual`/`severity`/etc.) are
hand-set, direction-correct judgment calls — not regression coefficients
estimated from real loan performance data. `config/scenario_template.yaml`
enforces monotonic ordering (e.g. Severe's default rate can't come out lower
than Mild's) as a backstop, independent of whether the betas are "right."

See `docs/LIMITATIONS.md` for what a back-tested version of this would need.

## Running It

From the repo root:

```bash
python3 data_calibration/scripts/01_pull_fred.py
python3 data_calibration/scripts/02_pull_fhfa.py
python3 data_calibration/scripts/03_prepare_panel.py
python3 data_calibration/scripts/04_calibrate_assumptions.py
python3 model/run_validation.py \
  --scenario-config data_calibration/config/scenarios_calibrated.yaml \
  --output-root data_calibration/runs
```

## Output Files

- `data/processed/macro_panel_monthly.csv` — `date`, `mortgage_rate`,
  `unemployment_rate`, `hpi_index`, `hpi_yoy`, `source_timestamp`.
- `config/scenarios_calibrated.yaml` — `meta` (as-of date, generated-at,
  source URLs, window used) plus `v1_scenarios[]` / `v2_scenarios[]`, each
  with the calibrated parameters for Base/Mild_Stress/Severe_Stress.

## Non-Production Boundaries

Suitable for transparent prototype demonstration and model-method discussion.
Not suitable for institutional credit decisions. Does not include deal-level
legal waterfall parsing, loan-level calibration against agency performance
data, or formal model-risk validation. See `docs/LIMITATIONS.md`.
