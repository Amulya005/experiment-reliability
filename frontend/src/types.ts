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
  inference: {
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
  privacy: string;
};
