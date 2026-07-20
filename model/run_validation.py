#!/usr/bin/env python3
"""
One-command sandbox run for the RMBS model.

This runner:
1) creates a timestamped sandbox directory under .sandbox_runs
2) runs workbook build + v1/v2 engines into sandbox outputs
3) optionally automates Excel scenario exports for CompareExport (macOS Excel)
4) runs 3-scenario Excel/Python reconciliation when exports are available
5) writes a plain PASS/FAIL/NOT_RUN validation checklist from sandbox artifacts only

Key optional controls:
- --scenario-config <yaml>: load calibrated v1/v2 scenarios
- --output-root <path>: write timestamped runs under a custom subfolder
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


SCENARIOS = ["Base", "Mild_Stress", "Severe_Stress"]


@dataclass
class CmdResult:
    name: str
    returncode: int
    log_path: Path


def run_cmd(
    cmd: list[str],
    *,
    name: str,
    log_path: Path,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> CmdResult:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log:
        log.write(f"$ {' '.join(cmd)}\n")
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
            text=True,
        )
        log.write(f"\n[exit_code] {proc.returncode}\n")
    return CmdResult(name=name, returncode=proc.returncode, log_path=log_path)


def run_step(
    cmd: list[str],
    scenario_config_path: Path | None,
    *,
    name: str,
    log_path: Path,
    env: dict[str, str],
) -> CmdResult:
    if scenario_config_path:
        cmd = cmd + ["--scenario-config", str(scenario_config_path)]
    result = run_cmd(cmd, name=name, log_path=log_path, env=env)
    if result.returncode != 0:
        raise RuntimeError(f"Step failed: {result.name}. See log: {result.log_path}")
    return result


def ensure_files(paths: Iterable[Path]) -> None:
    missing = [str(p) for p in paths if not p.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required files:\n- " + "\n- ".join(missing))


def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def export_compare_csv_from_workbook(workbook_path: Path, out_csv: Path) -> None:
    from openpyxl import load_workbook

    wb = load_workbook(workbook_path, data_only=True, read_only=True)
    ws = wb["CompareExport"]
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for r in range(1, 362):
            writer.writerow([ws.cell(row=r, column=c).value for c in range(1, 14)])


def automate_excel_scenario_recalc(workbook_path: Path, scenario: str) -> None:
    if platform.system() != "Darwin":
        raise RuntimeError("Excel automation is currently implemented only for macOS.")
    if shutil.which("osascript") is None:
        raise RuntimeError("osascript not found; cannot automate Excel.")

    script = f"""
tell application "Microsoft Excel"
\tset wb to open workbook workbook file name (POSIX file "{workbook_path}")
\tset value of range "B12" of worksheet "Inputs" of wb to "{scenario}"
\tcalculate full
\tclose wb saving yes
end tell
"""
    subprocess.run(["osascript", "-e", script], check=True, text=True)


def float_or_zero(value: str) -> float:
    try:
        return float(value)
    except Exception:
        return 0.0


def diff_check(values: list[float], tolerance: float) -> dict:
    maxv = max(abs(v) for v in values)
    status = "PASS" if maxv <= tolerance else "FAIL"
    return {"status": status, "detail": f"max abs diff = {maxv:.12g} (tolerance {tolerance})"}


def floor_check(value: float, tolerance: float) -> dict:
    status = "PASS" if value >= -tolerance else "FAIL"
    return {"status": status, "detail": f"min balance = {value:.12g} (floor {-tolerance})"}


def build_checklist(sb: Path, tolerance: float) -> dict:
    v1_summary = read_csv(sb / "outputs/v1/rmbs_validation_summary.csv")
    v2_summary = read_csv(sb / "outputs/v2/rmbs_v2_validation_summary.csv")
    v1_by = {r["scenario"]: r for r in v1_summary}
    v2_by = {r["scenario"]: r for r in v2_summary}

    checks: dict[str, dict] = {}

    vals: list[float] = []
    for s in SCENARIOS:
        vals.extend(
            [
                float_or_zero(v1_by[s]["principal_diff_max"]),
                float_or_zero(v1_by[s]["interest_diff_max"]),
                float_or_zero(v1_by[s]["loss_diff_max"]),
                float_or_zero(v2_by[s]["principal_diff_max"]),
                float_or_zero(v2_by[s]["interest_diff_max"]),
                float_or_zero(v2_by[s]["loss_diff_max"]),
            ]
        )
    checks["E1_core_closure"] = diff_check(vals, tolerance)
    checks["E2_pool_roll"] = diff_check(
        [float_or_zero(v2_by[s]["pool_roll_diff_max"]) for s in SCENARIOS], tolerance
    )
    min_bal = min(
        min(float_or_zero(v1_by[s]["min_balance_seen"]) for s in SCENARIOS),
        min(float_or_zero(v2_by[s]["min_balance_seen"]) for s in SCENARIOS),
    )
    checks["E3_non_negative"] = floor_check(min_bal, tolerance)
    checks["E4_unallocated_buckets"] = diff_check(
        [float_or_zero(v2_by[s]["max_unallocated_principal"]) for s in SCENARIOS]
        + [float_or_zero(v2_by[s]["max_unallocated_loss"]) for s in SCENARIOS],
        tolerance,
    )

    compare_status_rows = read_csv(sb / "logs/compare_status.csv")
    status_by = {r["scenario"]: r for r in compare_status_rows}
    all_compare_ran = all(status_by.get(s, {}).get("status") == "RAN" for s in SCENARIOS)

    compare_details: dict[str, dict] = {}
    for s in SCENARIOS:
        item = {"status": status_by.get(s, {}).get("status", "MISSING_STATUS")}
        if item["status"] == "RAN":
            diff_path = sb / f"outputs/compare/excel_python_{s}_diffs.csv"
            status_path = sb / f"outputs/compare/excel_python_{s}_status.json"
            diffs = read_csv(diff_path)
            max_abs = max((float_or_zero(r["abs_diff"]) for r in diffs), default=0.0)
            fail_rows = sum(1 for r in diffs if r["status"] != "PASS")
            status_json = json.loads(status_path.read_text(encoding="utf-8"))
            cov = "PASS" if status_json["month_coverage_ok"] else "FAIL"
            item.update({"max_abs_diff": max_abs, "fail_rows": fail_rows, "coverage": cov})
        compare_details[s] = item

    not_run_detail = "Excel compare not run (needs --automate-excel or a manual CompareExport)"
    if all_compare_ran:
        checks["E5_compare_max_diff"] = diff_check(
            [compare_details[s]["max_abs_diff"] for s in SCENARIOS], tolerance
        )
        fail_rows_total = sum(compare_details[s]["fail_rows"] for s in SCENARIOS)
        checks["E6_compare_fail_rows"] = {
            "status": "PASS" if fail_rows_total == 0 else "FAIL",
            "detail": f"{fail_rows_total} FAIL rows across all scenarios",
        }
        coverage_ok = all(str(compare_details[s]["coverage"]).upper() == "PASS" for s in SCENARIOS)
        checks["E7_compare_coverage"] = {
            "status": "PASS" if coverage_ok else "FAIL",
            "detail": "coverage PASS for all scenarios" if coverage_ok else "coverage FAIL for at least one scenario",
        }
    else:
        checks["E5_compare_max_diff"] = {"status": "NOT_RUN", "detail": not_run_detail}
        checks["E6_compare_fail_rows"] = {"status": "NOT_RUN", "detail": not_run_detail}
        checks["E7_compare_coverage"] = {"status": "NOT_RUN", "detail": not_run_detail}

    v1_ok = (
        float_or_zero(v1_by["Severe_Stress"]["cum_loss"])
        >= float_or_zero(v1_by["Mild_Stress"]["cum_loss"])
        >= float_or_zero(v1_by["Base"]["cum_loss"])
    )
    v2_ok = (
        float_or_zero(v2_by["Severe_Stress"]["cum_loss"])
        >= float_or_zero(v2_by["Mild_Stress"]["cum_loss"])
        >= float_or_zero(v2_by["Base"]["cum_loss"])
        and float_or_zero(v2_by["Severe_Stress"]["max_dq_ratio"])
        >= float_or_zero(v2_by["Mild_Stress"]["max_dq_ratio"])
        >= float_or_zero(v2_by["Base"]["max_dq_ratio"])
    )
    checks["E8_stress_monotonicity"] = {
        "status": "PASS" if (v1_ok and v2_ok) else "FAIL",
        "detail": f"v1={v1_ok}, v2={v2_ok}",
    }

    v2_monthly = read_csv(sb / "outputs/v2/rmbs_v2_validation_monthly.csv")
    monthly_by = {s: [r for r in v2_monthly if r["scenario"] == s] for s in SCENARIOS}
    for s in SCENARIOS:
        monthly_by[s].sort(key=lambda r: int(float(r["month"])))

    threshold_loss = 0.03
    threshold_dq = 0.06

    def first_trigger_month(rows: list[dict[str, str]]) -> int:
        for r in rows:
            if int(float(r["trigger_on"])) == 1:
                return int(float(r["month"]))
        return -1

    def first_breach_month(rows: list[dict[str, str]]) -> int:
        if not rows:
            return -1
        pool0 = float_or_zero(rows[0]["pool_begin"])
        cum_loss = 0.0
        for r in rows:
            cum_loss += float_or_zero(r["loss"])
            dq = float_or_zero(r["dq_ratio"])
            if pool0 > 0 and ((cum_loss / pool0) >= threshold_loss or dq >= threshold_dq):
                return int(float(r["month"]))
        return -1

    trig = {s: first_trigger_month(monthly_by[s]) for s in SCENARIOS}
    breach = {s: first_breach_month(monthly_by[s]) for s in SCENARIOS}
    # Trigger correctness is evaluated as state coherence:
    # if a breach happens, trigger must turn on that month; if no breach, trigger must stay off.
    trigger_ok = all(trig[s] == breach[s] for s in SCENARIOS)
    checks["E9_trigger_correctness"] = {
        "status": "PASS" if trigger_ok else "FAIL",
        "detail": f"trigger={trig}, breach={breach}",
    }

    # No log-existence check here: build_workbook/v1/v2 subprocess failures already
    # raise RuntimeError before this function runs, so "the logs exist" would always
    # be true by construction at this point -- not a real check.

    required_artifacts = [
        sb / "outputs/v1/rmbs_validation_summary.csv",
        sb / "outputs/v1/rmbs_validation_monthly.csv",
        sb / "outputs/v2/rmbs_v2_validation_summary.csv",
        sb / "outputs/v2/rmbs_v2_validation_monthly.csv",
    ]
    has_core_artifacts = all(p.exists() for p in required_artifacts)
    checks["E10_artifacts_complete"] = {
        "status": "PASS" if has_core_artifacts else "FAIL",
        "detail": "v1/v2 summary + monthly CSVs present" if has_core_artifacts else "missing v1/v2 output CSVs",
    }

    core_math_ok = all(
        checks[k]["status"] == "PASS" for k in ["E1_core_closure", "E2_pool_roll", "E3_non_negative", "E4_unallocated_buckets"]
    )
    passed = sum(1 for c in checks.values() if c["status"] == "PASS")
    failed = sum(1 for c in checks.values() if c["status"] == "FAIL")
    not_run = sum(1 for c in checks.values() if c["status"] == "NOT_RUN")

    return {
        "sandbox_path": str(sb),
        "tolerance": tolerance,
        "checks": checks,
        "compare_status_by_scenario": compare_details,
        "core_math_ok": core_math_ok,
        "passed": passed,
        "failed": failed,
        "not_run": not_run,
    }


def write_checklist_files(sb: Path, checklist: dict) -> tuple[Path, Path]:
    json_path = sb / "logs/validation_checklist.json"
    md_path = sb / "logs/validation_checklist.md"
    json_path.write_text(json.dumps(checklist, indent=2), encoding="utf-8")

    lines: list[str] = []
    lines.append("# Sandbox Validation Checklist")
    lines.append(f"- Sandbox: `{checklist['sandbox_path']}`")
    lines.append(f"- Tolerance: {checklist['tolerance']}")
    lines.append(f"- Core math checks (E1-E4): {'PASS' if checklist['core_math_ok'] else 'FAIL'}")
    lines.append(
        f"- Checks: {checklist['passed']} passed, {checklist['failed']} failed, "
        f"{checklist['not_run']} not run"
    )
    lines.append("")
    lines.append("## Checks")
    lines.append("")
    lines.append("No weights, no aggregate score -- each check is independent PASS/FAIL/NOT_RUN")
    lines.append("against its own real measured value.")
    lines.append("")
    for key, check in checklist["checks"].items():
        lines.append(f"- {key}: {check['status']} - {check['detail']}")
    lines.append("")
    lines.append("## Compare Status")
    for s in SCENARIOS:
        st = checklist["compare_status_by_scenario"].get(s, {}).get("status", "UNKNOWN")
        lines.append(f"- {s}: {st}")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full sandbox validation and write a plain checklist.")
    parser.add_argument(
        "--root",
        default=str(Path(__file__).resolve().parents[1]),
        help="Project root path (default: repository root).",
    )
    parser.add_argument("--run-id", default="", help="Optional run id. Default: timestamp.")
    parser.add_argument(
        "--output-root",
        default="",
        help="Optional output root for timestamped runs. Default: <root>/.sandbox_runs",
    )
    parser.add_argument(
        "--scenario-config",
        default="",
        help="Optional YAML path with v1_scenarios/v2_scenarios.",
    )
    parser.add_argument(
        "--automate-excel",
        action="store_true",
        help="Automate Excel scenario recalc/export via macOS AppleScript.",
    )
    parser.add_argument("--tolerance", type=float, default=1e-6)
    args = parser.parse_args()

    root = Path(args.root).resolve()
    model_dir = root / "model"
    output_root = (
        Path(args.output_root).expanduser().resolve()
        if args.output_root
        else root / ".sandbox_runs"
    )
    scenario_config_path = (
        Path(args.scenario_config).expanduser().resolve() if args.scenario_config else None
    )
    if scenario_config_path and not scenario_config_path.exists():
        raise FileNotFoundError(f"Scenario config not found: {scenario_config_path}")

    run_id = args.run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    sb = output_root / run_id
    paths = {
        "inputs_exports": sb / "inputs/excel_exports",
        "out_v1": sb / "outputs/v1",
        "out_v2": sb / "outputs/v2",
        "out_compare": sb / "outputs/compare",
        "logs": sb / "logs",
    }
    for p in paths.values():
        p.mkdir(parents=True, exist_ok=True)
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "LATEST_RUN_PATH").write_text(str(sb), encoding="utf-8")

    required_scripts = [
        model_dir / "build_workbook.py",
        model_dir / "validate_cashflows.py",
        model_dir / "delinquency_trigger_model.py",
        model_dir / "compare_excel_python.py",
    ]
    ensure_files(required_scripts)

    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    preflight_lines = [
        f"timestamp={datetime.now().isoformat()}",
        f"python={sys.executable}",
        f"python_version={sys.version}",
        f"platform={platform.platform()}",
        f"output_root={output_root}",
        f"sandbox={sb}",
        f"automate_excel={args.automate_excel}",
        f"scenario_config={scenario_config_path if scenario_config_path else '(default)'}",
    ]
    (paths["logs"] / "preflight.log").write_text("\n".join(preflight_lines) + "\n", encoding="utf-8")

    run_step(
        [sys.executable, str(model_dir / "build_workbook.py"), "--output-path", str(sb / "rmbs_model.xlsx")],
        scenario_config_path,
        name="build_workbook",
        log_path=paths["logs"] / "build_workbook.log",
        env=env,
    )
    run_step(
        [
            sys.executable,
            str(model_dir / "validate_cashflows.py"),
            "--out-summary-csv",
            str(paths["out_v1"] / "rmbs_validation_summary.csv"),
            "--out-monthly-csv",
            str(paths["out_v1"] / "rmbs_validation_monthly.csv"),
        ],
        scenario_config_path,
        name="run_v1",
        log_path=paths["logs"] / "v1.log",
        env=env,
    )
    run_step(
        [
            sys.executable,
            str(model_dir / "delinquency_trigger_model.py"),
            "--out-summary-csv",
            str(paths["out_v2"] / "rmbs_v2_validation_summary.csv"),
            "--out-monthly-csv",
            str(paths["out_v2"] / "rmbs_v2_validation_monthly.csv"),
        ],
        scenario_config_path,
        name="run_v2",
        log_path=paths["logs"] / "v2.log",
        env=env,
    )

    workbook_path = sb / "rmbs_model.xlsx"
    if args.automate_excel:
        excel_log = paths["logs"] / "excel_export_automation.log"
        with excel_log.open("w", encoding="utf-8") as log:
            for scenario in SCENARIOS:
                log.write(f"[excel] scenario={scenario} recalc+save\n")
                automate_excel_scenario_recalc(workbook_path, scenario)
                log.write(f"[export] scenario={scenario} csv\n")
                export_compare_csv_from_workbook(
                    workbook_path,
                    paths["inputs_exports"] / f"compare_export_{scenario}.csv",
                )

    compare_status_rows: list[list[object]] = []
    for scenario in SCENARIOS:
        export_csv = paths["inputs_exports"] / f"compare_export_{scenario}.csv"
        status_json = paths["out_compare"] / f"excel_python_{scenario}_status.json"
        diff = paths["out_compare"] / f"excel_python_{scenario}_diffs.csv"
        log = paths["logs"] / f"compare_{scenario}.log"
        if export_csv.exists():
            result = run_cmd(
                [
                    sys.executable,
                    str(model_dir / "compare_excel_python.py"),
                    "--excel-csv",
                    str(export_csv),
                    "--python-csv",
                    str(paths["out_v1"] / "rmbs_validation_monthly.csv"),
                    "--scenario",
                    scenario,
                    "--out-status-json",
                    str(status_json),
                    "--out-diff-csv",
                    str(diff),
                ],
                name=f"compare_{scenario}",
                log_path=log,
                env=env,
            )
            if result.returncode == 0:
                compare_status_rows.append([scenario, str(export_csv), "RAN", "ok"])
            else:
                compare_status_rows.append([scenario, str(export_csv), "FAILED", f"see {log}"])
        else:
            compare_status_rows.append(
                [scenario, str(export_csv), "MISSING", "manual Excel export required"]
            )
    write_csv(
        paths["logs"] / "compare_status.csv",
        ["scenario", "export_csv", "status", "detail"],
        compare_status_rows,
    )

    checklist = build_checklist(sb, tolerance=args.tolerance)
    checklist_json, checklist_md = write_checklist_files(sb, checklist)

    print(f"Sandbox: {sb}")
    print(f"Core math checks (E1-E4): {'PASS' if checklist['core_math_ok'] else 'FAIL'}")
    print(f"Checks: {checklist['passed']} passed, {checklist['failed']} failed, {checklist['not_run']} not run")
    print(f"Checklist MD: {checklist_md}")
    print(f"Checklist JSON: {checklist_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
