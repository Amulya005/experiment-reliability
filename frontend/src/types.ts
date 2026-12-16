export type Finding = {
  id: string;
  detected: boolean;
  status: 'detected' | 'not_detected' | 'not_run';
  severity: string;
  evidence: string;
  explanation: string;
  potential_impact: string;
  recommendation: string;
  p_value: number | null;
};

export type SensitivityScenario = {
  method: string;
  assumptions: {
    control_missing_conversion_rate: number;
    treatment_missing_conversion_rate: number;
  };
  control: {
    assigned_n: number;
    observed_n: number;
    missing_n: number;
    observed_conversions: number;
    observed_conversion_rate: number | null;
    sensitivity_adjusted_conversion_rate: number;
  };
  treatment: {
    assigned_n: number;
    observed_n: number;
    missing_n: number;
    observed_conversions: number;
    observed_conversion_rate: number | null;
    sensitivity_adjusted_conversion_rate: number;
  };
  risk_difference: number;
  interpretation: string;
  inference_note: string;
};

export type TippingPoint = {
  status:
    | 'tipping_point_exists'
    | 'no_tipping_point_effect_always_positive'
    | 'no_tipping_point_effect_always_negative'
    | 'no_treatment_missing_outcomes';
  assumed_control_missing_conversion_rate?: number;
  treatment_missing_conversion_rate_at_zero_effect: number | null;
  control_adjusted_conversion_rate?: number;
  minimum_possible_effect?: number;
  maximum_possible_effect?: number;
  interpretation?: string;
};

export type SensitivityAnalysis = {
  assumption_scenario: SensitivityScenario;
  tipping_point: TippingPoint;
  design_note?: string;
  grid: {
    method: string;
    scenario_count: number;
    scenarios: Array<{
      control_missing_conversion_rate: number;
      treatment_missing_conversion_rate: number;
      risk_difference: number;
    }>;
    tipping_points: TippingPoint[];
  };
};


type Reliability = {
  status: "asymptotic" | "caution" | "unavailable" | "degenerate" | "exact" | "monte_carlo";
  target: string;
  reference: string;
  reason_codes: string[];
  inferential_p_value: number | null;
  equivalence_test: false;
};

export type MultiArmComparison = {
  reliability?: Reliability;
  arm_a: string;
  arm_b: string;
  risk_difference: number;
  arm_a_rate: number;
  arm_b_rate: number;
  ci_low: number | null;
  ci_high: number | null;
  p_value: number;
  holm_adjusted_p_value: number;
  significant_after_holm: boolean;
  test_method: string;
  comparison_family: string;
  test_null_hypothesis?: string;
  confidence_interval_method?: string;
  confidence_interval_status?: string;
  standard_error?: number;
};

export type RandomizationInference = {
  reliability?: Reliability;
  method: string;
  test_type: string;
  statistic_name: string;
  statistic: number;
  p_value: number;
  alpha: number;
  significant: boolean;
  p_value_method: string;
  allocation_design: string;
  conditioning_scope: string;
  design_assumption_warning: string;
  arms: string[];
  counts_by_group: Record<string, Record<string, number>>;
  assignment_space_size: number | string;
  assignment_space_decimal?: string;
  enumerated_or_sampled_assignments: number;
  exceedance_count: number;
  seed: number | null;
  requested_method: string;
  used_method: string;
  null_hypothesis: string;
  interpretation: string;
  limitations: string[];
};

export type MultiArmAnalysis = {
  randomization_inference?: RandomizationInference;
  control_arm: string;
  alpha: number;
  allocation_design?: string;
  strata_column?: string | null;
  standardization_weights?: Record<string, number> | null;
  design_inference_status?: 'estimated' | 'not_estimable' | 'not_required';
  design_inference_note?: string;
  stratum_details?: Array<Record<string, unknown>> | null;
  arms: Array<{
    arm: string;
    assigned_n: number;
    observed_n: number;
    missing_n: number;
    conversions: number;
    conversion_rate: number;
    standardized_conversion_rate?: number;
    missing_rate: number;
    risk_difference_vs_control: number;
    ci_low_vs_control: number | null;
    ci_high_vs_control: number | null;
    p_value_vs_control: number;
    holm_adjusted_p_value_vs_control: number;
    relative_lift_vs_control: number | null;
  }>;
  omnibus: {
    reliability?: Reliability;
    method: string;
    statistic: number | null;
    p_value: number | null;
    degrees_of_freedom: number;
    significant: boolean;
    test_status?: string;
    minimum_expected_cell_count: number;
    expected_cell_counts?: number[][];
    sparse_expected_cells: boolean;
    caution: string;
  };
  planned_control_comparisons: MultiArmComparison[];
  all_pairwise_secondary_comparisons: MultiArmComparison[];
  missingness_comparison: {
    p_value: number | null;
    absolute_rate_range: number;
    rates_by_arm: Record<string, number>;
    method: string;
    sparse_expected_cells: boolean;
  };
  sensitivity_analysis?: {
    design_note?: string;
    assumptions: Record<string, number>;
    adjusted_conversion_rates: Record<string, number>;
    comparisons_vs_control: Record<string, {
      risk_difference_vs_control: number;
      tipping_point: { status: string; treatment_missing_conversion_rate_at_zero_effect: number | null };
    }>;
    pairwise_grids: Record<string, {
    scenario_count: number;
    scenarios: Array<{ control_missing_conversion_rate: number; treatment_missing_conversion_rate: number; risk_difference: number }>;
  }>;
    inference_note: string;
  };
  interpretation: string;
  inference_note: string;
};

export type ParticipantUnitAudit = {
  status: 'not_run' | 'detected' | 'not_detected';
  identifier_column: string;
  unique_units: number | null;
  duplicate_identifier_groups: number | null;
  extra_rows_for_duplicate_identifiers: number | null;
  conflicting_assignment_groups: number | null;
  conflicting_stratum_groups: number | null;
  conflicting_observed_outcome_groups: number | null;
  exact_duplicate_rows: number | null;
  severity: string;
  interpretation: string;
  recommendation: string;
  privacy_note: string;
};

export type SecondOpinionComparison = {
  contrast: string;
  crude_effect: number;
  design_standardized_effect: number;
  standardized_minus_crude: number;
  direction_reversal: boolean;
};

export type SecondOpinion = {
  status: 'available' | 'not_applicable' | 'not_estimable';
  effect_scale?: string;
  comparisons: SecondOpinionComparison[];
  direction_reversal_count?: number;
  interpretation: string;
};

export type ReproducibilityManifest = {
  manifest_version: string;
  file_name: string;
  dataset_sha256: string;
  manifest_sha256: string;
  hash_algorithm: string;
  row_count: number;
  columns: string[];
  schema_mode: string;
  analysis_configuration: Record<string, unknown>;
  software: Record<string, string>;
  storage: string;
};

export type AuditReport = {
  file_name: string;
  rows_received: number;
  columns_received: string[];
  missing_outcomes: number;
  overall_status: 'review_required' | 'incomplete_checks' | 'no_major_issues_detected';
  interpretation: string;
  decision_guidance: string;
  detected_finding_count: number;
  not_run_finding_count: number;
  findings: Finding[];
  inference?: {
    control_n: number;
    treatment_n: number;
    control_assigned_n: number;
    treatment_assigned_n: number;
    control_conversions: number;
    treatment_conversions: number;
    control_rate: number;
    treatment_rate: number;
    estimate_type: string;
    estimate_label: string;
    observed_effect: number;
    complete_case_effect: number;
    missing_outcome_bounds: {
      lower: number;
      upper: number;
      interpretation: string;
    };
    ci_low: number | null;
    ci_high: number | null;
    p_value: number;
    significant: boolean;
    alpha: number;
    test_method: string;
    allocation_design?: string;
    strata_column?: string | null;
    control_crude_rate?: number;
    treatment_crude_rate?: number;
    confidence_interval_method?: string;
    confidence_interval_status?: string;
    standardization_weights?: Record<string, number> | null;
    stratum_details?: Array<Record<string, unknown>> | null;
    inference_note?: string;
    design_inference_status?: 'estimated' | 'not_estimable' | 'not_required';
    design_inference_note?: string;
    test_null_hypothesis?: string;
    control_missing_n: number;
    treatment_missing_n: number;
  };
  sensitivity_analysis?: SensitivityAnalysis;
  multi_arm_analysis?: MultiArmAnalysis;
  participant_unit_audit?: ParticipantUnitAudit;
  second_opinion?: SecondOpinion;
  reproducibility_manifest?: ReproducibilityManifest;
  privacy: string;
};
