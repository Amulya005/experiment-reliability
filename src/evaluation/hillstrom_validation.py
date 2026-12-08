"""End-to-end validation of Experiment Reliability on the Hillstrom field experiment.

The raw Hillstrom file is retained unchanged. Exact-row deduplication is reported
only as a sensitivity analysis because the source has no stable customer ID.
Outcome-dependent missingness is injected into a copy for a controlled MNAR
method check; it is never described as native missingness in the source data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, norm
from statsmodels.stats.multitest import multipletests

from src.auditing.audit import audit_experiment
from src.statistics.missingness_sensitivity import (
    build_sensitivity_grid,
    find_treatment_tipping_point,
    run_mnar_sensitivity,
)
from src.statistics.validate_experiment import validate_experiment

REQUIRED_COLUMNS = {
    "recency", "history_segment", "history", "mens", "womens",
    "zip_code", "newbie", "channel", "segment", "visit", "conversion", "spend",
}
TREATMENT_ARMS = ("Mens E-Mail", "Womens E-Mail")
CONTROL_ARM = "No E-Mail"


def load_hillstrom(path: str | Path) -> pd.DataFrame:
    """Load and schema-check the original 12-column CSV without cleaning it."""
    data = pd.read_csv(path)
    missing = REQUIRED_COLUMNS - set(data.columns)
    if missing:
        raise ValueError(f"Hillstrom file is missing required columns: {sorted(missing)}")
    if data.empty:
        raise ValueError("Hillstrom file contains no rows.")

    expected_arms = set(TREATMENT_ARMS) | {CONTROL_ARM}
    observed_arms = set(data["segment"].dropna().astype(str).unique())
    if observed_arms != expected_arms:
        raise ValueError(
            f"Unexpected segment values. Expected {sorted(expected_arms)}, "
            f"found {sorted(observed_arms)}."
        )

    for column in ("visit", "conversion", "mens", "womens", "newbie"):
        numeric = pd.to_numeric(data[column], errors="coerce")
        invalid_text = data[column].notna() & numeric.isna()
        if invalid_text.any() or not set(numeric.dropna().unique()).issubset({0, 1}):
            raise ValueError(f"Column {column!r} must contain only binary 0/1 values or missing values.")
    return data


def profile_source_data(data: pd.DataFrame) -> dict[str, Any]:
    """Capture raw-data quality signals without silently modifying or dropping rows."""
    spend = pd.to_numeric(data["spend"], errors="coerce")
    positive_spend = spend.loc[spend > 0]
    quantiles = spend.quantile([0, .25, .5, .75, .9, .95, .99, 1]).to_dict()

    binary_columns = ("visit", "conversion", "mens", "womens", "newbie")
    binary_invalid = {
        column: int((~pd.to_numeric(data[column], errors="coerce").isin([0, 1])
                     & data[column].notna()).sum())
        for column in binary_columns
    }

    return {
        "rows": int(len(data)),
        "columns": int(len(data.columns)),
        "column_names": list(data.columns),
        "missing_by_column": {str(k): int(v) for k, v in data.isna().sum().items()},
        "total_missing_cells": int(data.isna().sum().sum()),
        "exact_duplicate_rows": int(data.duplicated().sum()),
        "exact_duplicate_row_pct": float(data.duplicated().mean() * 100),
        "rows_after_exact_deduplication": int(len(data.drop_duplicates())),
        "segment_counts": {str(k): int(v) for k, v in data["segment"].value_counts(dropna=False).items()},
        "categorical_values": {
            column: sorted(data[column].dropna().astype(str).unique().tolist())
            for column in ("history_segment", "zip_code", "channel", "segment")
        },
        "binary_invalid_values": binary_invalid,
        "spend": {
            "zero_count": int((spend == 0).sum()),
            "positive_count": int((spend > 0).sum()),
            "positive_pct": float((spend > 0).mean() * 100),
            "negative_count": int((spend < 0).sum()),
            "missing_count": int(spend.isna().sum()),
            "quantiles_usd": {str(k): float(v) for k, v in quantiles.items()},
            "positive_spend_quantiles_usd": {
                str(k): float(v)
                for k, v in positive_spend.quantile([0, .25, .5, .75, .9, .95, .99, 1]).to_dict().items()
            } if not positive_spend.empty else {},
        },
        "logical_consistency": {
            "conversion_without_visit": int(((data["conversion"] == 1) & (data["visit"] == 0)).sum()),
            "positive_spend_without_conversion": int(((spend > 0) & (data["conversion"] == 0)).sum()),
            "conversion_with_zero_spend": int(((data["conversion"] == 1) & (spend == 0)).sum()),
        },
        "stable_customer_identifier_present": any(
            column.lower() in {"customer_id", "userid", "user_id", "customerid"}
            for column in data.columns
        ),
    }


def make_binary_contrast(
    data: pd.DataFrame,
    treatment_arm: str,
    control_arm: str = CONTROL_ARM,
    outcome_column: str = "conversion",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Map one original campaign arm vs control to the app's binary CSV contract."""
    if treatment_arm == control_arm:
        raise ValueError("Treatment and control arms must be different.")
    selected = data.loc[data["segment"].isin([treatment_arm, control_arm])].copy()
    if selected.empty or set(selected["segment"].unique()) != {treatment_arm, control_arm}:
        raise ValueError("Both requested experiment arms must be present.")
    frame = pd.DataFrame({
        "assigned_treatment": (selected["segment"] == treatment_arm).astype(int),
        "converted": pd.to_numeric(selected[outcome_column], errors="raise").astype(float),
    }, index=selected.index)
    return selected, frame


def manual_pooled_z_test(frame: pd.DataFrame) -> dict[str, float]:
    """Independently calculate the pooled two-proportion z statistic and p-value."""
    outcome = frame["converted"]
    assignment = frame["assigned_treatment"]
    control = outcome.loc[assignment == 0].dropna()
    treatment = outcome.loc[assignment == 1].dropna()
    n_t, n_c = len(treatment), len(control)
    x_t, x_c = int(treatment.sum()), int(control.sum())
    p_t, p_c = x_t / n_t, x_c / n_c
    pooled = (x_t + x_c) / (n_t + n_c)
    standard_error = math.sqrt(pooled * (1 - pooled) * (1 / n_t + 1 / n_c))
    if standard_error == 0:
        z_statistic = 0.0 if p_t == p_c else math.copysign(math.inf, p_t - p_c)
        p_value = 1.0 if p_t == p_c else 0.0
    else:
        z_statistic = (p_t - p_c) / standard_error
        p_value = float(2 * norm.sf(abs(z_statistic)))
    return {
        "treatment_n": int(n_t), "control_n": int(n_c),
        "treatment_conversions": int(x_t), "control_conversions": int(x_c),
        "treatment_rate": float(p_t), "control_rate": float(p_c),
        "risk_difference": float(p_t - p_c),
        "z_statistic": float(z_statistic), "p_value": float(p_value),
    }


def _analyze_duplicate_sensitivity(selected: pd.DataFrame, treatment_arm: str) -> dict[str, Any]:
    deduplicated = selected.drop_duplicates().copy()
    _, dedup_frame = make_binary_contrast(deduplicated, treatment_arm)
    result = validate_experiment(dedup_frame)
    return {
        "exact_rows_removed_in_sensitivity_only": int(len(selected) - len(deduplicated)),
        "rows_after_exact_deduplication": int(len(deduplicated)),
        "deduplicated_risk_difference": float(result["observed_effect"]),
        "all_rows_risk_difference": None,
        "effect_change_vs_all_rows_percentage_points": None,
        "interpretation": (
            "Sensitivity only. The raw source has no stable customer identifier, so exact "
            "identical rows cannot be proven to be duplicate customers. The primary analysis "
            "retains every source row."
        ),
    }


def run_mnar_stress_test(
    frame: pd.DataFrame,
    seed: int = 20261208,
    missing_if_converted: float = 0.70,
    missing_if_not_converted: float = 0.08,
) -> dict[str, Any]:
    """Mask known outcomes with an outcome-dependent mechanism and check MNAR recovery.

    Because the original outcomes remain available in this benchmark function,
    the realized conversion share among masked outcomes is used as an oracle
    assumption. This validates the sensitivity calculation; it is not an
    assumption that would be observable in a real missing-data analysis.
    """
    for name, value in (("missing_if_converted", missing_if_converted),
                        ("missing_if_not_converted", missing_if_not_converted)):
        if not 0 <= value <= 1:
            raise ValueError(f"{name} must be between 0 and 1.")
    if missing_if_converted == missing_if_not_converted:
        raise ValueError("The stress test must depend on the unobserved outcome (MNAR).")

    full_data = frame.copy()
    if full_data["converted"].isna().any():
        raise ValueError("The controlled MNAR stress test requires fully observed source outcomes.")
    full_truth = validate_experiment(full_data)
    original_outcomes = full_data["converted"].astype(int).to_numpy()
    assignment = full_data["assigned_treatment"].to_numpy()
    probabilities = np.where(
        original_outcomes == 1, missing_if_converted, missing_if_not_converted
    )
    missing_mask = np.random.default_rng(seed).random(len(full_data)) < probabilities
    masked = full_data.copy()
    masked.loc[missing_mask, "converted"] = np.nan

    oracle_rates: dict[str, float] = {}
    missing_by_arm: dict[str, dict[str, int]] = {}
    for arm, label in ((0, "control"), (1, "treatment")):
        arm_mask = (assignment == arm)
        hidden = original_outcomes[arm_mask & missing_mask]
        if len(hidden) == 0:
            raise ValueError(f"No outcomes were masked in the {label} arm; change the seed or mechanism.")
        oracle_rates[label] = float(hidden.mean())
        missing_by_arm[label] = {
            "assigned_n": int(arm_mask.sum()),
            "missing_n": int((arm_mask & missing_mask).sum()),
            "missing_rate_pct": float((arm_mask & missing_mask).sum() / arm_mask.sum() * 100),
            "masked_conversions": int(hidden.sum()),
        }

    complete_case = validate_experiment(masked)
    adjusted = run_mnar_sensitivity(
        masked,
        control_missing_conversion_rate=oracle_rates["control"],
        treatment_missing_conversion_rate=oracle_rates["treatment"],
    )
    tipping = find_treatment_tipping_point(
        masked, control_missing_conversion_rate=oracle_rates["control"]
    )
    grid = build_sensitivity_grid(masked)
    true_effect = float(full_truth["observed_effect"])
    recovered_effect = float(adjusted["risk_difference"])

    return {
        "status": "passed" if abs(recovered_effect - true_effect) < 1e-12 else "failed",
        "classification": "controlled_simulation_on_real_source_rows_not_native_missingness",
        "seed": int(seed),
        "missing_if_converted_probability": float(missing_if_converted),
        "missing_if_not_converted_probability": float(missing_if_not_converted),
        "missingness_is_outcome_dependent": True,
        "missing_outcomes_total": int(missing_mask.sum()),
        "missing_by_arm": missing_by_arm,
        "oracle_missing_conversion_rates": oracle_rates,
        "full_data_risk_difference_ground_truth": true_effect,
        "masked_complete_case_risk_difference": float(complete_case["observed_effect"]),
        "masked_complete_case_bias_percentage_points": float(
            (complete_case["observed_effect"] - true_effect) * 100
        ),
        "mnar_adjusted_risk_difference": recovered_effect,
        "absolute_recovery_error": float(abs(recovered_effect - true_effect)),
        "tipping_point": tipping,
        "sensitivity_grid_scenario_count": int(grid["scenario_count"]),
        "oracle_assumption_caveat": (
            "The arm-specific conversion shares among masked outcomes are known only because "
            "this is a controlled validation with the original outcomes retained. In real data, "
            "these shares are unobserved and must be varied as analyst-specified sensitivity assumptions."
        ),
    }


def analyze_contrast(data: pd.DataFrame, treatment_arm: str, seed: int) -> dict[str, Any]:
    selected, frame = make_binary_contrast(data, treatment_arm)
    core = validate_experiment(frame)
    baseline = manual_pooled_z_test(frame)
    fisher_table = [
        [baseline["treatment_conversions"], baseline["treatment_n"] - baseline["treatment_conversions"]],
        [baseline["control_conversions"], baseline["control_n"] - baseline["control_conversions"]],
    ]
    fisher_p = float(fisher_exact(fisher_table, alternative="two-sided").pvalue)

    duplicate = _analyze_duplicate_sensitivity(selected, treatment_arm)
    audit = audit_experiment(frame, expected_allocation_ratio=0.5)
    duplicate["all_rows_risk_difference"] = float(core["observed_effect"])
    duplicate["effect_change_vs_all_rows_percentage_points"] = float(
        (duplicate["deduplicated_risk_difference"] - core["observed_effect"]) * 100
    )

    return {
        "treatment_arm": treatment_arm,
        "control_arm": CONTROL_ARM,
        "source_rows_in_contrast": int(len(selected)),
        "core_audit_inference": core,
        "audit_status": audit["overall_status"],
        "audit_findings": [
            {"id": finding["id"], "status": finding["status"], "evidence": finding["evidence"]}
            for finding in audit["findings"]
        ],
        "independent_baseline": {
            **baseline,
            "fisher_exact_two_sided_p_value": fisher_p,
            "absolute_effect_difference_vs_core": float(
                abs(baseline["risk_difference"] - core["observed_effect"])
            ),
            "absolute_p_value_difference_vs_core": float(abs(baseline["p_value"] - core["p_value"])),
            "agreement_check_passed": bool(
                abs(baseline["risk_difference"] - core["observed_effect"]) < 1e-12
                and abs(baseline["p_value"] - core["p_value"]) < 1e-10
            ),
        },
        "exact_duplicate_sensitivity": duplicate,
        "controlled_mnar_stress_test": run_mnar_stress_test(frame, seed=seed),
    }


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_validation(data_path: str | Path, seed: int = 20261208) -> dict[str, Any]:
    data = load_hillstrom(data_path)
    profile = profile_source_data(data)
    comparisons = [
        analyze_contrast(data, arm, seed + index)
        for index, arm in enumerate(TREATMENT_ARMS)
    ]
    raw_p_values = [item["core_audit_inference"]["p_value"] for item in comparisons]
    adjusted = multipletests(raw_p_values, alpha=0.05, method="holm")[1]
    for item, adjusted_p in zip(comparisons, adjusted):
        item["holm_adjusted_p_value"] = float(adjusted_p)

    return {
        "study": "Hillstrom MineThatData E-Mail Analytics Challenge",
        "source_data_path": str(data_path),
        "source_data_sha256": sha256_file(data_path),
        "seed": int(seed),
        "provenance": {
            "origin": "Kevin Hillstrom, MineThatData E-Mail Analytics and Data Mining Challenge, 20 March 2008",
            "original_source": "https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html",
            "dataset_documentation": "https://www.tensorflow.org/datasets/catalog/hillstrom",
            "attribution": "Kevin Hillstrom / MineThatData. The public challenge file has no machine-readable license statement; retain attribution and check original terms before redistribution.",
            "design": "Three randomized groups: Mens E-Mail, Womens E-Mail, and No E-Mail control; outcomes tracked for two weeks.",
        },
        "source_data_profile": profile,
        "primary_outcome": "conversion",
        "primary_comparisons": comparisons,
        "methods": {
            "primary": "Project complete-case two-proportion procedure; assignment arm defines analysis group.",
            "independent_baseline": "Manual pooled two-proportion z calculation plus two-sided Fisher exact robustness p-value.",
            "confidence_interval": "Project Newcombe score interval; not the same object as the hypothesis-test p-value.",
            "multiplicity": "Holm adjustment across the two treatment-versus-control conversion comparisons.",
            "duplicate_sensitivity": "Exact-row deduplication shown only as sensitivity; raw rows retained for primary analysis.",
            "mnar_stress": "Outcome-dependent masking on a copy, with known masked outcomes retained to check the algorithm against ground truth.",
        },
    }


def render_markdown(result: dict[str, Any]) -> str:
    p = result["source_data_profile"]
    lines = [
        "# Hillstrom Real-Data Validation Report",
        "",
        "> Generated by `python -m src.evaluation.hillstrom_validation`. The source CSV is never rewritten.",
        "",
        "## Executive summary",
        "",
        f"- Raw source: **{p['rows']:,} rows × {p['columns']} columns**.",
        f"- Missing source cells: **{p['total_missing_cells']:,}**.",
        f"- Exact duplicate rows: **{p['exact_duplicate_rows']:,} ({p['exact_duplicate_row_pct']:.2f}%)**; not automatically removed.",
        f"- Source SHA-256: `{result['source_data_sha256']}`.",
        f"- Positive-spend rows: **{p['spend']['positive_count']:,} ({p['spend']['positive_pct']:.2f}%)**.",
        "- Both binary campaign contrasts are compared with an independent pooled-z baseline and Fisher exact robustness check; Holm correction covers the two conversion comparisons.",
        "- MNAR stress results use artificial outcome-dependent masking on a copy of real rows; this is not native missingness in Hillstrom.",
        "",
        "## Provenance and experiment design",
        "",
        result["provenance"]["design"],
        "",
        f"Source: [{result['provenance']['original_source']}]({result['provenance']['original_source']}). Dataset documentation: [{result['provenance']['dataset_documentation']}]({result['provenance']['dataset_documentation']}).",
        "",
        "The raw file has no stable customer identifier. Identical rows may represent repeated records or distinct customers with identical recorded attributes; the data alone cannot resolve this.",
        "",
        "## Data-quality profile",
        "",
        "| Check | Result |",
        "|---|---:|",
        f"| Rows × columns | {p['rows']:,} × {p['columns']} |",
        f"| Missing cells | {p['total_missing_cells']:,} |",
        f"| Exact duplicate rows | {p['exact_duplicate_rows']:,} ({p['exact_duplicate_row_pct']:.2f}%) |",
        f"| Rows after exact deduplication (diagnostic only) | {p['rows_after_exact_deduplication']:,} |",
        f"| Positive spend | {p['spend']['positive_count']:,} ({p['spend']['positive_pct']:.2f}%) |",
        f"| Zero spend | {p['spend']['zero_count']:,} |",
        f"| Negative spend | {p['spend']['negative_count']:,} |",
        f"| Conversion without visit | {p['logical_consistency']['conversion_without_visit']:,} |",
        f"| Positive spend without conversion | {p['logical_consistency']['positive_spend_without_conversion']:,} |",
        f"| Conversion with zero spend | {p['logical_consistency']['conversion_with_zero_spend']:,} |",
        "",
        "### Raw category values",
        "",
    ]
    for column, values in p["categorical_values"].items():
        lines.append(f"- `{column}`: {', '.join('`' + value + '`' for value in values)}")
    lines.extend([
        "",
        "Category labels are reported as stored. Potential spelling variants are not silently normalized.",
        "",
        "## Conversion analysis and baseline comparison",
        "",
        "| Treatment vs control | n (treat/control) | Conversions (treat/control) | Risk difference | Newcombe 95% CI | Core z p-value | Manual z p-value | Fisher exact p-value | Holm p-value | Audit status |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for item in result["primary_comparisons"]:
        core = item["core_audit_inference"]
        base = item["independent_baseline"]
        lines.append(
            f"| {item['treatment_arm']} vs No E-Mail | "
            f"{core['treatment_assigned_n']:,}/{core['control_assigned_n']:,} | "
            f"{core['treatment_conversions']:,}/{core['control_conversions']:,} | "
            f"{core['observed_effect'] * 100:+.4f} pp | "
            f"[{core['ci_low'] * 100:+.4f}, {core['ci_high'] * 100:+.4f}] pp | "
            f"{core['p_value']:.6g} | {base['p_value']:.6g} | "
            f"{base['fisher_exact_two_sided_p_value']:.6g} | "
            f"{item['holm_adjusted_p_value']:.6g} | {item['audit_status']} |"
        )
    lines.extend([
        "",
        "The manual pooled-z calculation is implemented separately from the project inference function. Matching risk differences and z-test p-values are an implementation-parity check; Fisher exact is a distinct robustness test. The project Newcombe confidence interval is reported separately from test significance. The app audit is also recorded: because the source lacks an exposure column, it should be `incomplete_checks` rather than a misleading fully checked status.",
        "",
        "## Exact-duplicate sensitivity (not a cleaning decision)",
        "",
        "| Contrast | Exact rows removed in sensitivity | All-row effect | Deduplicated effect | Effect change |",
        "|---|---:|---:|---:|---:|",
    ])
    for item in result["primary_comparisons"]:
        d = item["exact_duplicate_sensitivity"]
        lines.append(
            f"| {item['treatment_arm']} vs No E-Mail | {d['exact_rows_removed_in_sensitivity_only']:,} | "
            f"{d['all_rows_risk_difference'] * 100:+.4f} pp | "
            f"{d['deduplicated_risk_difference'] * 100:+.4f} pp | "
            f"{d['effect_change_vs_all_rows_percentage_points']:+.4f} pp |"
        )
    lines.extend([
        "",
        "No rows are removed from the primary results. Deduplication can alter the estimand and weights; without a customer key, exact matching is not proof of duplicate people.",
        "",
        "## Controlled MNAR stress test",
        "",
        "This section masks outcomes with `P(missing | conversion=1) = 0.70` and `P(missing | conversion=0) = 0.08`. The original values are retained by the benchmark only to calculate the realized missing-outcome conversion rate (an oracle assumption) and check whether the implementation recovers the full-data risk difference.",
        "",
        "| Contrast | Hidden total | Complete-case effect | Full-data truth | MNAR-adjusted effect | Recovery error | Grid scenarios |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for item in result["primary_comparisons"]:
        m = item["controlled_mnar_stress_test"]
        lines.append(
            f"| {item['treatment_arm']} vs No E-Mail | {m['missing_outcomes_total']:,} | "
            f"{m['masked_complete_case_risk_difference'] * 100:+.4f} pp | "
            f"{m['full_data_risk_difference_ground_truth'] * 100:+.4f} pp | "
            f"{m['mnar_adjusted_risk_difference'] * 100:+.4f} pp | "
            f"{m['absolute_recovery_error']:.3g} | {m['sensitivity_grid_scenario_count']} |"
        )
    lines.extend([
        "",
        "The exact arm-specific oracle assumptions and missingness counts are in the JSON output. Recovery is a software-validation result under known ground truth, not evidence that real-world missing-outcome rates can be estimated from observed data.",
        "",
        "## Audit interpretation and limitations",
        "",
        "- The source contains three arms; the app's two-arm interface is validated through two separate campaign-versus-control contrasts. The two primary conversion p-values are Holm-adjusted.",
        "- The source provides assignment segment but no separate observed exposure column. Assignment/exposure consistency therefore cannot be checked; the corresponding audit finding should remain `not_run` rather than be imputed from assignment.",
        "- The SRM diagnostic assumes independent Bernoulli allocation with a 50% share within each selected two-arm contrast. The original three-arm randomization procedure and any fixed-allocation constraints should be verified before treating that p-value as dispositive.",
        "- The source has no native missing outcomes. MNAR masking above is a seeded controlled simulation, not an observed source-data defect.",
        "- Exact duplicate rows are ambiguous because there is no stable customer identifier. Primary results retain all rows; the dedup result is a sensitivity check only.",
        "- Spend is strongly zero-inflated. This validation profiles spend but does not claim that the binary conversion audit is a revenue model or profitability assessment.",
        "- Results depend on the source's randomization and independence assumptions. They do not establish current performance, commercial impact, or causal transportability to another retailer.",
        "- The challenge CSV has no machine-readable license statement. Attribute Kevin Hillstrom/MineThatData and verify the original terms before redistributing the raw file.",
        "",
        "## Reproduction",
        "",
        "```powershell",
        "python -m src.evaluation.hillstrom_validation --data data/raw/hillstrom.csv --output-dir reports/generated",
        "```",
        "",
        "The JSON output contains full quality metrics, test comparisons, exact-duplicate sensitivities, MNAR stress-test assumptions, and 121-point sensitivity-grid counts.",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/raw/hillstrom.csv", help="Path to the original Hillstrom CSV")
    parser.add_argument("--output-dir", default="reports/generated", help="Directory for generated JSON and Markdown reports")
    parser.add_argument("--seed", type=int, default=20261208, help="Seed for controlled outcome-masking stress tests")
    args = parser.parse_args()

    result = run_validation(args.data, seed=args.seed)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "hillstrom_validation_results.json"
    markdown_path = output_dir / "hillstrom_validation_results.md"
    json_path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(result), encoding="utf-8")
    print(f"Validation complete: {json_path}")
    print(f"Markdown report: {markdown_path}")
    for item in result["primary_comparisons"]:
        m = item["controlled_mnar_stress_test"]
        print(
            f"{item['treatment_arm']} vs {CONTROL_ARM}: "
            f"risk difference={item['core_audit_inference']['observed_effect']:.6f}, "
            f"Holm p={item['holm_adjusted_p_value']:.6g}, "
            f"MNAR recovery error={m['absolute_recovery_error']:.3g}, "
            f"grid={m['sensitivity_grid_scenario_count']}"
        )
        if m["status"] != "passed":
            raise SystemExit(f"MNAR recovery test failed for {item['treatment_arm']}.")
        if not item["independent_baseline"]["agreement_check_passed"]:
            raise SystemExit(f"Baseline parity failed for {item['treatment_arm']}.")


if __name__ == "__main__":
    main()
