"""Run a native three-arm conversion analysis of the Hillstrom email experiment."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.auditing.multi_arm_audit import audit_multi_arm_experiment


def prepare_hillstrom_upload_frame(data: pd.DataFrame) -> pd.DataFrame:
    """Map the original 12-column source to the API's categorical three-arm CSV."""
    required = {"segment", "conversion"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Hillstrom source missing columns: {sorted(missing)}")
    if data["segment"].isna().any():
        raise ValueError("Hillstrom segment contains missing assignment labels.")
    conversion = pd.to_numeric(data["conversion"], errors="coerce")
    invalid_conversion = data["conversion"].notna() & conversion.isna()
    if invalid_conversion.any() or not set(conversion.dropna().unique()).issubset({0, 1}):
        raise ValueError("Hillstrom conversion must contain only binary 0/1 values or blanks.")
    expected_arms = {"No E-Mail", "Mens E-Mail", "Womens E-Mail"}
    found_arms = set(data["segment"].astype(str).unique())
    if found_arms != expected_arms:
        raise ValueError(f"Expected exactly {sorted(expected_arms)}; found {sorted(found_arms)}")
    return pd.DataFrame({
        "assigned_arm": data["segment"].astype(str).str.strip(),
        "converted": conversion,
    })


def build_hillstrom_multi_arm_report(data_path: str | Path) -> dict[str, Any]:
    data = pd.read_csv(data_path)
    frame = prepare_hillstrom_upload_frame(data)
    allocation_assumption = {
        "No E-Mail": 1 / 3,
        "Mens E-Mail": 1 / 3,
        "Womens E-Mail": 1 / 3,
    }
    report = audit_multi_arm_experiment(
        frame,
        control_arm="No E-Mail",
        alpha=0.05,
        expected_arm_allocation=allocation_assumption,
    )
    analysis = report["multi_arm_analysis"]
    return {
        "study": "Hillstrom MineThatData E-Mail Analytics Challenge",
        "source_path": str(data_path),
        "rows": int(len(data)),
        "assigned_arm_column": "segment",
        "outcome_column": "conversion",
        "control_arm": "No E-Mail",
        "allocation_assumption": allocation_assumption,
        "allocation_assumption_note": "Equal one-third allocation is an analyst-specified assumption for the allocation diagnostic; confirm the original randomization protocol before treating this SRM result as definitive.",
        "exposure_note": "The source file has no separate observed exposure-arm field; exposure consistency is therefore not assessed.",
        "native_missing_outcomes": int(frame["converted"].isna().sum()),
        "analysis": analysis,
        "findings": report["findings"],
        "overall_status": report["overall_status"],
        "interpretation": report["interpretation"],
        "limitations": [
            "This is a complete-case binary conversion analysis across all three randomized segments.",
            "The omnibus chi-square p-value is an asymptotic test; inspect expected cell counts.",
            "Holm adjustment is applied across the two pre-specified treatment-versus-control contrasts. The all-pairwise family is reported separately as secondary.",
            "The source has no separate observed exposure field, so assignment/exposure mismatch cannot be tested.",
            "No causal or commercial claim should be transported beyond the historical study without additional evidence.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    a = report["analysis"]
    lines = [
        "# Hillstrom Native Three-Arm Analysis",
        "",
        f"- Rows: **{report['rows']:,}**",
        f"- Control: **{report['control_arm']}**",
        f"- Native missing outcomes: **{report['native_missing_outcomes']:,}**",
        f"- Overall audit status: **{report['overall_status']}**",
        "",
        "## Arm-level conversion results",
        "",
        "| Arm | Assigned | Observed | Conversions | Conversion rate | Risk difference vs control | 95% CI vs control | Holm-adjusted p |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in a["arms"]:
        lines.append(
            f"| {arm['arm']} | {arm['assigned_n']:,} | {arm['observed_n']:,} | {arm['conversions']:,} | "
            f"{arm['conversion_rate']:.4%} | {arm['risk_difference_vs_control'] * 100:+.4f} pp | "
            f"[{arm['ci_low_vs_control'] * 100:+.4f}, {arm['ci_high_vs_control'] * 100:+.4f}] pp | "
            f"{arm['holm_adjusted_p_value_vs_control']:.6g} |"
        )
    lines.extend([
        "",
        "## Omnibus test",
        "",
        f"- Method: `{a['omnibus']['method']}`",
        f"- Statistic: {a['omnibus']['statistic']:.6f}",
        f"- Degrees of freedom: {a['omnibus']['degrees_of_freedom']}",
        f"- p-value: {a['omnibus']['p_value']:.8g}",
        f"- Minimum expected cell: {a['omnibus']['minimum_expected_cell_count']:.3f}",
        f"- Caution: {a['omnibus']['caution']}",
        "",
        "The omnibus test assesses whether any conversion proportion differs across the three arms; it does not identify the differing pair.",
        "",
        "## Planned treatment-versus-control contrasts",
        "",
        "| Contrast | Risk difference | 95% CI | Raw p | Holm-adjusted p | Test |",
        "|---|---:|---:|---:|---:|---|",
    ])
    for x in a["planned_control_comparisons"]:
        lines.append(
            f"| {x['arm_a']} vs {x['arm_b']} | {x['risk_difference'] * 100:+.4f} pp | "
            f"[{x['ci_low'] * 100:+.4f}, {x['ci_high'] * 100:+.4f}] pp | {x['p_value']:.6g} | "
            f"{x['holm_adjusted_p_value']:.6g} | {x['test_method']} |"
        )
    lines.extend([
        "",
        "## Secondary all-pairwise family",
        "",
        "| Contrast | Risk difference | 95% CI | Holm-adjusted p |",
        "|---|---:|---:|---:|",
    ])
    for x in a["all_pairwise_secondary_comparisons"]:
        lines.append(
            f"| {x['arm_a']} vs {x['arm_b']} | {x['risk_difference'] * 100:+.4f} pp | "
            f"[{x['ci_low'] * 100:+.4f}, {x['ci_high'] * 100:+.4f}] pp | {x['holm_adjusted_p_value']:.6g} |"
        )
    lines.extend([
        "",
        "## Diagnostics and limitations",
        "",
        f"- Allocation diagnostic: `{report['findings'][0]['status']}`. {report['allocation_assumption_note']}",
        f"- Exposure diagnostic: `{report['findings'][1]['status']}`. {report['exposure_note']}",
        f"- Missingness diagnostic: `{report['findings'][2]['status']}`. Native missingness is {report['native_missing_outcomes']}.",
        "",
    ])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/raw/hillstrom.csv")
    parser.add_argument("--output-dir", default="reports/generated")
    parser.add_argument(
        "--export-api-csv",
        action="store_true",
        help="Also write a two-column assigned_arm/converted CSV for upload in the web app.",
    )
    args = parser.parse_args()
    result = build_hillstrom_multi_arm_report(args.data)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "hillstrom_three_arm_results.json"
    md_path = output_dir / "hillstrom_three_arm_results.md"
    json_path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(result), encoding="utf-8")
    print(f"Three-arm report: {md_path}")
    print(f"Three-arm JSON: {json_path}")
    if args.export_api_csv:
        upload_frame = prepare_hillstrom_upload_frame(pd.read_csv(args.data))
        upload_path = output_dir / "hillstrom_three_arm_upload.csv"
        upload_frame.to_csv(upload_path, index=False)
        print(f"Three-arm web-app upload CSV: {upload_path}")
    print(f"Omnibus p-value: {result['analysis']['omnibus']['p_value']:.8g}")
    for item in result["analysis"]["planned_control_comparisons"]:
        print(f"{item['arm_a']} vs {item['arm_b']}: RD={item['risk_difference']:.6f}, Holm p={item['holm_adjusted_p_value']:.8g}")


if __name__ == "__main__":
    main()
