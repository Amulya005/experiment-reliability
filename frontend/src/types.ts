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
  privacy: string;
};
