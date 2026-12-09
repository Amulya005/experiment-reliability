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


export type MultiArmComparison = {
  arm_a: string;
  arm_b: string;
  risk_difference: number;
  arm_a_rate: number;
  arm_b_rate: number;
  ci_low: number;
  ci_high: number;
  p_value: number;
  holm_adjusted_p_value: number;
  significant_after_holm: boolean;
  test_method: string;
  comparison_family: string;
};

export type MultiArmAnalysis = {
  control_arm: string;
  alpha: number;
  arms: Array<{
    arm: string;
    assigned_n: number;
    observed_n: number;
    missing_n: number;
    conversions: number;
    conversion_rate: number;
    missing_rate: number;
    risk_difference_vs_control: number;
    ci_low_vs_control: number;
    ci_high_vs_control: number;
    p_value_vs_control: number;
    holm_adjusted_p_value_vs_control: number;
    relative_lift_vs_control: number | null;
  }>;
  omnibus: {
    method: string;
    statistic: number;
    p_value: number;
    degrees_of_freedom: number;
    significant: boolean;
    minimum_expected_cell_count: number;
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
    ci_low: number;
    ci_high: number;
    p_value: number;
    significant: boolean;
    alpha: number;
    test_method: string;
    control_missing_n: number;
    treatment_missing_n: number;
  };
  sensitivity_analysis?: SensitivityAnalysis;
  multi_arm_analysis?: MultiArmAnalysis;
  privacy: string;
};
