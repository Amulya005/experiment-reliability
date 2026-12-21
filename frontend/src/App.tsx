import { useEffect, useRef, useState } from 'react';
import {
  Activity, Play, ChevronDown, CircleMinus, ChartColumn,
  ArrowDownToLine,
  CheckCircle2,
  CircleAlert,
  FileSpreadsheet,
  ArrowRight, Layers3, Scale, Mail, TriangleAlert, Users, Split, FileQuestion,
  ShieldCheck,
  UploadCloud,
  X,
} from 'lucide-react';
import type { AuditReport, Finding, MultiArmAnalysis, SensitivityAnalysis } from './types';

const API_URL = import.meta.env.VITE_API_URL || '';
const pct = (value: number) => `${(value * 100).toFixed(2)}%`;
const pp = (value: number) => `${value >= 0 ? '+' : ''}${(value * 100).toFixed(2)} pp`;
const pText = (value: number | null) => value === null ? 'Not estimable' : value.toPrecision(3);
const ciText = (low: number | null, high: number | null) => low === null || high === null ? 'Not estimable' : `${pp(low)} to ${pp(high)}`;

export const simulations = [
  { id: 'healthy', title: 'Healthy A/B test', detail: 'Balanced allocation and matching exposure', Icon: Users },
  { id: 'allocation', title: 'Allocation mismatch', detail: 'Check an unexpected sample ratio', Icon: Scale },
  { id: 'exposure', title: 'Exposure mismatch', detail: 'Compare assignment with delivery', Icon: Split },
  { id: 'missing', title: 'Missing outcomes', detail: 'Explore conversion assumptions', Icon: FileQuestion },
  { id: 'multi', title: 'Three-arm experiment', detail: 'Compare treatments across two blocks', Icon: Layers3 },
  { id: 'rare', title: 'Rare conversions', detail: 'Inspect sparse cells and the sharp null', Icon: TriangleAlert },
];
const demos = [
  ...simulations,
  { id: 'hillstrom', title: 'Hillstrom email study', detail: 'Local data · 64,000 assignments', Icon: Mail },
];

async function submitAudit(params: URLSearchParams, body: FormData): Promise<AuditReport> {
  const response = await fetch(`${API_URL}/api/audit?${params}`, {
    method: 'POST', body, signal: AbortSignal.timeout(65000),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data?.reproducibility_manifest) {
    throw new Error(typeof data?.detail === 'string' ? data.detail :
      `Audit unavailable (HTTP ${response.status}). Check the service and try again.`);
  }
  return data;
}

function Interval({label, effect, low, high, alpha, scale}: {
  label: string; effect: number; low: number | null; high: number | null; alpha: number; scale?: number;
}) {
  if (low === null || high === null) return null;
  const bound = scale ?? Math.max(Math.abs(low), Math.abs(high), Math.abs(effect), .001) * 1.12;
  const position = (x: number) => 50 + 50*x/bound;
  return <figure className="interval">
    <figcaption>{label} · {pp(effect)} <span>{Math.round(100*(1-alpha))}% CI {ciText(low,high)}</span></figcaption>
    <svg viewBox="0 0 600 32" role="img" aria-label={`${label} ${pp(effect)}, interval ${ciText(low,high)}`}>
      <path d="M0 16H600" stroke="#becdd9" strokeWidth="2"/>
      <path d="M300 0V32" stroke="#475569" strokeDasharray="4 2"/>
      <line x1={6*position(low)} x2={6*position(high)} y1="16" y2="16" stroke="#087567" strokeWidth="6"/>
      <circle cx={6*position(effect)} cy="16" r="7" fill="#133856" stroke="white" strokeWidth="2"/>
    </svg>
    <div><span>{pp(-bound)}</span><span>0 pp · no difference</span><span>{pp(bound)}</span></div>
  </figure>;
}

function statusLabel(status: AuditReport['overall_status']) {
  if (status === 'review_required') return 'Review required';
  if (status === 'incomplete_checks') return 'Incomplete checks';
  return 'No diagnostic flags';
}

function FindingCard({ finding }: { finding: Finding }) {
  const flagged = finding.detected;
  const skipped = finding.status === 'not_run';
  const state = flagged ? 'flagged' : skipped ? 'notrun' : 'clear';
  const Icon = flagged ? TriangleAlert : skipped ? CircleMinus : CheckCircle2;
  const name = finding.id === 'SRM' ? 'Sample ratio mismatch' : finding.id[0]+finding.id.slice(1).toLowerCase().replaceAll('_',' ');
  return <article className="finding">
    <details>
      <summary><Icon size={17}/>{name}
        <span className={`pill ${state}`}>{flagged ? 'Flagged · '+finding.severity : skipped ? 'Not run' : 'Passed'}</span><ChevronDown size={16}/>
      </summary>
      <p>{finding.explanation}</p>
      <p><b>Why it matters</b> {finding.potential_impact}</p>
      <p><b>Recommended action</b> {finding.recommendation}</p>
    </details>
    <p>{finding.evidence.replace(/(\d+)\.(\d+)%/g, (_, whole, decimals) => {
      const fraction = decimals.replace(/0+$/, '');
      return whole + (fraction ? '.' + fraction : '') + '%';
    })}</p>
  </article>;
}

function findings(report: AuditReport) {
  const priority = (f: Finding) => f.detected ? ['critical','high','medium','low'].indexOf(f.severity.toLowerCase()) : f.status==='not_run' ? 5 : 6;
  return [...report.findings].sort((a,b)=>priority(a)-priority(b)).map(f=><FindingCard key={f.id} finding={f}/>);
}

function SensitivityHeatmap({ analysis }: { analysis: SensitivityAnalysis }) {
  const rates = Array.from(new Set(analysis.grid.scenarios.map(
    item => item.control_missing_conversion_rate,
  ))).sort((a, b) => a - b);
  const lookup = new Map(
    analysis.grid.scenarios.map(item => [
      `${item.control_missing_conversion_rate.toFixed(4)}:${item.treatment_missing_conversion_rate.toFixed(4)}`,
      item.risk_difference,
    ]),
  );

  return <div className="heatmap-scroll" tabIndex={0}>
    <table className="sensitivity-grid" aria-label="Treatment effect under missing-outcome assumptions">
      <thead>
        <tr>
          <th scope="col">Control ↓ / Treatment →</th>
          {rates.map(rate => <th scope="col" key={rate}>{Math.round(rate * 100)}%</th>)}
        </tr>
      </thead>
      <tbody>
        {rates.map(controlRate => <tr key={controlRate}>
          <th scope="row">{Math.round(controlRate * 100)}%</th>
          {rates.map(treatmentRate => {
            const effect = lookup.get(`${controlRate.toFixed(4)}:${treatmentRate.toFixed(4)}`);
            if (effect === undefined) return <td key={treatmentRate}>Unavailable</td>;
            const tone = effect > 1e-10 ? 'positive' : effect < -1e-10 ? 'negative' : 'neutral';
            return <td className={`heat-cell ${tone}`} key={treatmentRate} title={`Control missing conversion: ${pct(controlRate)}; treatment missing conversion: ${pct(treatmentRate)}; effect: ${pp(effect)}`}>
              {pp(effect)}
            </td>;
          })}
        </tr>)}
      </tbody>
    </table>
  </div>;
}

function SensitivityResults({ analysis }: { analysis: SensitivityAnalysis }) {
  const point = analysis.tipping_point;
  const pointText = point.status === 'tipping_point_exists' && point.treatment_missing_conversion_rate_at_zero_effect != null && point.assumed_control_missing_conversion_rate != null
    ? `The estimated treatment effect reaches zero when ${pct(point.treatment_missing_conversion_rate_at_zero_effect)} of missing treatment outcomes are assumed to be conversions, holding the control assumption at ${pct(point.assumed_control_missing_conversion_rate)}.`
    : (point.interpretation ?? 'A tipping point could not be calculated.');

  return <section className="sensitivity-results" aria-live="polite">
    <div className="section-heading findings-heading">
      <div><span className="step">04</span><h2>Missing-outcome sensitivity</h2></div>
      <span className="muted">Pattern-mixture scenarios</span>
    </div>
    <p className="section-intro">
      These results show how the treatment-minus-control effect changes under explicit assumptions about conversion among participants whose outcomes are missing.
    </p>
    <div className="metric-grid">
      <Metric
        label="Scenario-adjusted effect"
        value={pp(analysis.assumption_scenario.risk_difference)}
        sub={`Control missing conversion: ${pct(analysis.assumption_scenario.assumptions.control_missing_conversion_rate)} · Treatment: ${pct(analysis.assumption_scenario.assumptions.treatment_missing_conversion_rate)}`}
      />
      <Metric
        label="Adjusted control conversion"
        value={pct(analysis.assumption_scenario.control.sensitivity_adjusted_conversion_rate)}
        sub={`${analysis.assumption_scenario.control.missing_n.toLocaleString()} missing control outcomes under the stated assumption`}
      />
      <Metric
        label="Adjusted treatment conversion"
        value={pct(analysis.assumption_scenario.treatment.sensitivity_adjusted_conversion_rate)}
        sub={`${analysis.assumption_scenario.treatment.missing_n.toLocaleString()} missing treatment outcomes under the stated assumption`}
      />
      <Metric
        label="Tipping point"
        value={point.status === 'tipping_point_exists' && point.treatment_missing_conversion_rate_at_zero_effect != null && point.assumed_control_missing_conversion_rate != null ? pct(point.treatment_missing_conversion_rate_at_zero_effect) : 'Not available'}
        sub={point.status === 'tipping_point_exists' && point.treatment_missing_conversion_rate_at_zero_effect != null && point.assumed_control_missing_conversion_rate != null ? 'Assumed conversion rate among missing treatment outcomes for a zero effect' : point.status.replaceAll('_', ' ')}
      />
    </div>
    <div className="tipping-note"><b>Tipping-point interpretation</b><p>{pointText}</p></div>
    <div className="heatmap-heading">
      <div><b>Two-arm sensitivity grid</b><span>{analysis.grid.scenario_count} assumption combinations</span></div>
      <div className="heatmap-legend"><span className="legend-positive"/> Positive <span className="legend-negative"/> Negative</div>
    </div>
    <SensitivityHeatmap analysis={analysis}/>
    <p className="sensitivity-caveat">
      {analysis.assumption_scenario.inference_note} {analysis.design_note ?? ''} The grid cells are scenario-based point estimates, not p-values, confidence intervals, or an automatic correction for missing data. Assumptions must be justified using subject-matter knowledge and sensitivity analysis.
    </p>
  </section>;
}


function MultiArmSensitivityGridView({ arm, grid }: {
  arm: string;
  grid: { scenario_count: number; scenarios: Array<{ control_missing_conversion_rate: number; treatment_missing_conversion_rate: number; risk_difference: number }> };
}) {
  const rates = Array.from(new Set(grid.scenarios.map(item => item.control_missing_conversion_rate))).sort((a, b) => a - b);
  const lookup = new Map(grid.scenarios.map(item => [
    `${item.control_missing_conversion_rate.toFixed(4)}:${item.treatment_missing_conversion_rate.toFixed(4)}`,
    item.risk_difference,
  ]));
  return <>
    <h4 className="multi-arm-subheading">{arm} vs control · {grid.scenario_count} scenarios</h4>
    <div className="heatmap-scroll" tabIndex={0}>
      <table className="sensitivity-grid" aria-label={`${arm} versus control missing-outcome sensitivity grid`}>
        <thead><tr><th scope="col">Control ↓ / {arm} →</th>{rates.map(rate => <th scope="col" key={rate}>{Math.round(rate * 100)}%</th>)}</tr></thead>
        <tbody>{rates.map(controlRate => <tr key={controlRate}>
          <th scope="row">{Math.round(controlRate * 100)}%</th>
          {rates.map(treatmentRate => {
            const effect = lookup.get(`${controlRate.toFixed(4)}:${treatmentRate.toFixed(4)}`);
            if (effect === undefined) return <td key={treatmentRate}>Unavailable</td>;
            const tone = effect > 1e-10 ? 'positive' : effect < -1e-10 ? 'negative' : 'neutral';
            return <td className={`heat-cell ${tone}`} key={treatmentRate} title={`Control missing conversion: ${pct(controlRate)}; ${arm} missing conversion: ${pct(treatmentRate)}; effect: ${pp(effect)}`}>{pp(effect)}</td>;
          })}
        </tr>)}</tbody>
      </table>
    </div>
  </>;
}

function MultiArmResults({ analysis }: { analysis: MultiArmAnalysis }) {
  const sensitivity = analysis.sensitivity_analysis;
  const scale = Math.max(.001,...analysis.planned_control_comparisons.flatMap(c=>
    [Math.abs(c.ci_low ?? 0), Math.abs(c.ci_high ?? 0), Math.abs(c.risk_difference)])) * 1.12;
  const meta = analysis.omnibus.reliability;
  const unavailable = analysis.design_inference_status === 'not_estimable' || meta?.status === 'unavailable';
  const degenerate = meta?.status === 'degenerate' || analysis.omnibus.test_status?.startsWith('degenerate') ||
    analysis.omnibus.method === 'degenerate_no_outcome_variation';
  const message = unavailable || analysis.omnibus.p_value === null || meta?.status === 'unavailable' ? 'Design-adjusted test unavailable' : degenerate ?
    'No informative test. Equivalence has not been established.' :
    meta?.status === 'caution' ? 'Interpret with caution. Review the diagnostics below.' :
    analysis.omnibus.significant ? 'Evidence of differences across arms' : 'No rejection. This does not establish equivalence.';
  return <section className="multi-arm-results">
    <div className="section-heading findings-heading"><div><span className="step">02</span><h2>Multi-arm analysis</h2></div><span className="muted">Control: {analysis.control_arm}</span></div>
    {analysis.design_inference_status === 'not_estimable' && <div className="tipping-note"><b>Design-adjusted inference unavailable</b><p>{analysis.design_inference_note} The pooled results below are exploratory context only.</p></div>}
    <div className="metric-grid">
      <Metric label={analysis.omnibus.method === 'stratified_wald_omnibus' ? "Design-adjusted omnibus p-value" : "Omnibus chi-square p-value"} value={unavailable || meta?.status === 'unavailable' || degenerate ? 'Unavailable' : pText(analysis.omnibus.p_value)} sub={message}/>
      <Metric label="Minimum expected cell" value={analysis.omnibus.minimum_expected_cell_count.toFixed(1)} sub={analysis.omnibus.sparse_expected_cells ? 'Sparse-cell caution applies' : 'All expected cells at least five'}/>
    </div>
    <p className="sensitivity-caveat">{analysis.omnibus.caution} The omnibus test does not identify which arms differ; consult the multiplicity-adjusted contrasts below.</p>
    {analysis.randomization_inference && <RandomizationInferenceResults result={analysis.randomization_inference}/>}
    <p className="sensitivity-help">Scroll wide tables horizontally.</p>
    <h3 className="multi-arm-subheading">Conversion by randomized arm</h3>
    <div className="table-scroll" tabIndex={0}><table className="multi-arm-table"><thead><tr><th>Assigned arm</th><th>Assigned</th><th>Observed</th><th>Missing</th><th>Conversions</th><th>Crude conversion rate</th><th>{analysis.design_inference_status === 'not_estimable' ? 'Design-adjusted rate' : 'Standardized rate'}</th><th>Risk difference vs control</th></tr></thead><tbody>
      {analysis.arms.map(arm => <tr key={arm.arm}><th>{arm.arm}{arm.arm === analysis.control_arm ? ' (control)' : ''}</th><td>{arm.assigned_n.toLocaleString()}</td><td>{arm.observed_n.toLocaleString()}</td><td>{arm.missing_n.toLocaleString()}</td><td>{arm.conversions.toLocaleString()}</td><td>{pct(arm.conversion_rate)}</td><td>{analysis.design_inference_status === 'not_estimable' ? 'Not estimable' : pct(arm.standardized_conversion_rate ?? arm.conversion_rate)}</td><td>{pp(arm.risk_difference_vs_control)}</td></tr>)}
    </tbody></table></div>
    {!unavailable && !degenerate && analysis.planned_control_comparisons.some(c=>c.ci_low!==null && c.ci_high!==null && !['degenerate','unavailable'].includes(c.reliability?.status ?? '')) &&
      <h3>Effects vs control · marginal intervals on a shared scale</h3>}
    {!unavailable && !degenerate && analysis.planned_control_comparisons.filter(item=>!['degenerate','unavailable'].includes(item.reliability?.status ?? '')).map(item =>
      <Interval scale={scale} key={item.arm_a} label={item.arm_a+' vs '+analysis.control_arm} effect={item.risk_difference}
        low={item.ci_low} high={item.ci_high} alpha={analysis.alpha}/>)}
    <h3 className="multi-arm-subheading">Planned treatment vs control contrasts</h3>
    <div className="table-scroll" tabIndex={0}><table className="multi-arm-table"><thead><tr><th>Contrast</th><th>Risk difference</th><th>{analysis.design_inference_status === 'estimated' ? 'Stratified Wald' : 'Newcombe'} {Math.round(100*(1-analysis.alpha))}% CI</th><th>Raw p</th><th>Holm p</th><th>Test</th></tr></thead><tbody>
      {analysis.planned_control_comparisons.map(item => <tr key={item.arm_a}><th>{item.arm_a} vs {item.arm_b}</th><td>{pp(item.risk_difference)}</td><td>{unavailable || degenerate || ['degenerate','unavailable'].includes(item.reliability?.status ?? '') ? 'Unavailable' : ciText(item.ci_low, item.ci_high)}</td><td>{unavailable || degenerate || item.reliability?.status === 'unavailable' || item.reliability?.status === 'degenerate' ? 'Unavailable' : item.p_value.toPrecision(3)}</td><td>{unavailable || degenerate || item.reliability?.status === 'unavailable' || item.reliability?.status === 'degenerate' ? 'Unavailable' : item.holm_adjusted_p_value.toPrecision(3)}</td><td>{item.test_method.replaceAll('_', ' ')}</td></tr>)}
    </tbody></table></div>
    <p className="sensitivity-caveat">The treatment-vs-control family is Holm-adjusted across all non-control arms. The following all-pairwise family is a separate, secondary family with its own Holm adjustment.</p>
    <h3 className="multi-arm-subheading">All pairwise comparisons (secondary)</h3>
    <div className="table-scroll" tabIndex={0}><table className="multi-arm-table"><thead><tr><th>Contrast</th><th>Risk difference</th><th>{Math.round(100*(1-analysis.alpha))}% CI</th><th>Holm p</th></tr></thead><tbody>
      {analysis.all_pairwise_secondary_comparisons.map(item => <tr key={`${item.arm_a}-${item.arm_b}`}><th>{item.arm_a} vs {item.arm_b}</th><td>{pp(item.risk_difference)}</td><td>{unavailable || degenerate || ['degenerate','unavailable'].includes(item.reliability?.status ?? '') ? 'Unavailable' : ciText(item.ci_low, item.ci_high)}</td><td>{unavailable || degenerate || item.reliability?.status === 'unavailable' || item.reliability?.status === 'degenerate' ? 'Unavailable' : item.holm_adjusted_p_value.toPrecision(3)}</td></tr>)}
    </tbody></table></div>
    <div className="tipping-note"><b>Missingness across arms</b><p>{Object.entries(analysis.missingness_comparison.rates_by_arm).map(([arm, rate]) => `${arm}: ${pct(rate)}`).join(' · ')} · range {pct(analysis.missingness_comparison.absolute_rate_range)} · {analysis.missingness_comparison.p_value === null ? 'no missingness test needed' : `p=${analysis.missingness_comparison.p_value.toPrecision(3)}`}</p></div>
    {sensitivity && <>
      <h3 className="multi-arm-subheading">Arm-specific MNAR sensitivity</h3>
      <p className="section-intro">Assumed conversion rates among missing outcomes: {Object.entries(sensitivity.assumptions).map(([arm, rate]) => `${arm}: ${pct(rate)}`).join(' · ')}</p>
      <div className="metric-grid">{Object.entries(sensitivity.adjusted_conversion_rates).map(([arm, rate]) => { const comparison = sensitivity.comparisons_vs_control[arm]; return <Metric key={arm} label={`${arm} adjusted conversion`} value={pct(rate)} sub={comparison ? `${pp(comparison.risk_difference_vs_control)} vs control` : 'Control arm'}/>; })}</div>
      <div className="table-scroll" tabIndex={0}><table className="multi-arm-table"><thead><tr><th>Treatment arm</th><th>Adjusted effect vs control</th><th>Tipping point</th><th>Pairwise scenarios</th></tr></thead><tbody>
        {Object.entries(sensitivity.comparisons_vs_control).map(([arm, result]) => <tr key={arm}><th>{arm}</th><td>{pp(result.risk_difference_vs_control)}</td><td>{result.tipping_point.treatment_missing_conversion_rate_at_zero_effect === null ? result.tipping_point.status.replaceAll('_', ' ') : pct(result.tipping_point.treatment_missing_conversion_rate_at_zero_effect)}</td><td>{sensitivity.pairwise_grids[arm]?.scenario_count ?? 0}</td></tr>)}
      </tbody></table></div>
      {Object.entries(sensitivity.pairwise_grids).map(([arm, grid]) => <MultiArmSensitivityGridView key={arm} arm={arm} grid={grid}/>)}
      <p className="sensitivity-caveat">{sensitivity.inference_note} {sensitivity.design_note ?? ''} Each 11 × 11 grid varies the control and one treatment-arm assumption; the other arm's assumptions do not enter that pairwise contrast.</p>
    </>}
    <p className="method-note">{analysis.inference_note}</p>
  </section>;
}

function RandomizationInferenceResults({ result }: { result: NonNullable<MultiArmAnalysis["randomization_inference"]> }) {
  const space = result.assignment_space_decimal ?? result.assignment_space_size;
  return <section className="method-note" aria-live="polite">
    <div className="section-heading findings-heading">
      <div><span className="step">02B</span><h2>Design-preserving randomization inference</h2></div>
      <span className="muted">{result.used_method.replaceAll("_", " ")}</span>
    </div>
    <div className="metric-grid">
      <Metric label="Conditional randomization p-value" value={result.reliability?.status === 'degenerate' ? 'Uninformative' : pText(result.p_value)}
        sub={result.reliability?.status === 'degenerate' ? 'Constant statistic. No evidence of equivalence.' :
          result.reliability?.status === 'caution' ? 'All sampled statistics tied. Interpret with caution.' : `α = ${result.alpha.toFixed(2)} · ${result.significant ? "Significant under the sharp null" : "Not significant under the sharp null"}`}/>
      <Metric label="Omnibus statistic" value={result.statistic.toFixed(4)}
        sub={result.statistic_name.replaceAll("_", " ")}/>
      <Metric label="Assignment space" value={typeof space === 'string' ?
        `${space[0]}.${space.slice(1, 4)}... x 10^${space.length - 1}` :
        space.toLocaleString()}
        sub={`${result.enumerated_or_sampled_assignments.toLocaleString()} assignments evaluated`}/>
      <Metric label="P-value calculation" value={result.p_value_method.replaceAll("_", " ")}
        sub={result.used_method === "monte_carlo" ? `Seed ${result.seed} · ${result.exceedance_count} exceedances` : `${result.exceedance_count} assignments at least as extreme`}/>
    </div>
    <p><b>Null hypothesis:</b> {result.null_hypothesis}</p>
    <p>{result.interpretation}</p>
    <p><b>Design assumption:</b> {result.design_assumption_warning}</p>
    <p><b>Limitations:</b> {result.limitations.join(" ")}</p>
  </section>;
}

function ReliabilityEvidence({ report }: { report: AuditReport }) {
  const unit = report.participant_unit_audit;
  const secondOpinion = report.second_opinion;
  const manifest = report.reproducibility_manifest;
  const unitStatus = unit?.status === 'detected'
    ? 'Review required'
    : unit?.status === 'not_detected'
      ? 'No repeats detected'
      : 'Not run';
  const duplicateGroups = unit?.duplicate_identifier_groups === null || unit?.duplicate_identifier_groups === undefined
    ? 'Not available'
    : unit.duplicate_identifier_groups.toLocaleString();
  const assignmentConflicts = unit?.conflicting_assignment_groups === null || unit?.conflicting_assignment_groups === undefined
    ? 'Not available'
    : unit.conflicting_assignment_groups.toLocaleString();
  const hash = manifest?.dataset_sha256 ?? 'Unavailable';

  return <section className="reliability-evidence">
    <div className="section-heading findings-heading">
      <div><span className="step">02A</span><h2>Independent reliability evidence</h2></div>
      <span className="muted">Unit integrity · estimator comparison · provenance</span>
    </div>
    <div className="metric-grid">
      <Metric label="Participant-unit integrity" value={unitStatus}
        sub={unit?.interpretation ?? 'No participant-unit audit was returned.'}/>
      <Metric label="Repeated identifier groups" value={duplicateGroups}
        sub={unit && unit.status !== 'not_run' ? `${unit.extra_rows_for_duplicate_identifiers ?? 0} extra rows · ${unit.exact_duplicate_rows ?? 0} exact duplicate rows` : 'Provide participant_id to run this check'}/>
      <Metric label="Conflicting assignment groups" value={assignmentConflicts}
        sub={unit && unit.status !== 'not_run' ? `${unit.conflicting_stratum_groups ?? 0} cross-stratum groups · ${unit.conflicting_observed_outcome_groups ?? 0} groups with differing observed outcomes` : 'Identifier values are not exposed'}/>
      <Metric label="Dataset SHA-256" value={hash.slice(0, 16) + (hash.length > 16 ? '…' : '')}
        sub={manifest ? `${manifest.row_count.toLocaleString()} rows · ${manifest.schema_mode} schema · full hash in JSON export` : 'No provenance manifest returned'}/>
    </div>
    {unit && <div className="method-note">
      <b>Participant-unit interpretation:</b> {unit.interpretation} {unit.recommendation}
      <br/><b>Privacy:</b> {unit.privacy_note}
    </div>}
    {secondOpinion && <div className="method-note">
      <b>Crude-versus-standardized second opinion:</b> {secondOpinion.interpretation}
      {secondOpinion.comparisons.length > 0 && <div className="comparison-list">
        {secondOpinion.comparisons.map(item => <p key={item.contrast}>
          <b>{item.contrast}:</b> crude {pp(item.crude_effect)} · standardized {pp(item.design_standardized_effect)}
          {' · difference '}{pp(item.standardized_minus_crude)}
          {item.direction_reversal ? ' · direction reversal' : ''}
        </p>)}
      </div>}
    </div>}
    {manifest && <div className="method-note">
      <b>Reproducibility manifest:</b> {manifest.hash_algorithm}. The exact uploaded bytes are identified by the hash above.
      Configuration and software versions are included in the downloadable JSON report. The uploaded CSV is not persisted.
    </div>}
  </section>;
}

export default function App() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [example, setExample] = useState('');
  const [loadingDemo, setLoadingDemo] = useState(false);
  const results = useRef<HTMLElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [alpha, setAlpha] = useState('0.05');
  const [allocation, setAllocation] = useState('0.5');
  const [allocationDesign, setAllocationDesign] = useState<'independent' | 'fixed_size' | 'stratified_independent' | 'blocked_fixed_size'>('independent');
  const [expectedAllocationByStratum, setExpectedAllocationByStratum] = useState('');
  const [analysisMode, setAnalysisMode] = useState<'two-arm' | 'multi-arm'>('two-arm');
  const [controlArm, setControlArm] = useState('No E-Mail');
  const [expectedArmAllocation, setExpectedArmAllocation] = useState('');
  const [multiArmRates, setMultiArmRates] = useState('');
  const [randomizationEnabled, setRandomizationEnabled] = useState(false);
  const [randomizationMethod, setRandomizationMethod] = useState<'auto' | 'exact' | 'monte_carlo'>('auto');
  const [randomizationResamples, setRandomizationResamples] = useState('9999');
  const [sensitivityEnabled, setSensitivityEnabled] = useState(false);
  const [controlMissingRate, setControlMissingRate] = useState('');
  const [treatmentMissingRate, setTreatmentMissingRate] = useState('');
  const [report, setReport] = useState<AuditReport | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [showHillstrom, setShowHillstrom] = useState(false);
  const [uploadLimit, setUploadLimit] = useState(10485760);
  const [apiState, setApiState] = useState<'checking' | 'online' | 'offline'>('checking');

  useEffect(() => {
    fetch(`${API_URL}/api/ready`, {signal: AbortSignal.timeout(15000)}).then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(data => { setShowHillstrom(data.hillstrom_available === true); setUploadLimit(data.max_upload_bytes ?? 10485760); setApiState('online'); }).catch(() => setApiState('offline'));
  }, []);

  useEffect(() => {
    if (report) {
      results.current?.focus({ preventScroll: true });
      results.current?.scrollIntoView({ block: 'start' });
    }
  }, [report]);

  async function loadDemo(id: string, instant = false) {
    setLoadingDemo(true); setError(''); setReport(null);
    try {
      const response = await fetch(`${API_URL}/api/examples/${id}`, { signal: AbortSignal.timeout(15000) });
      if (!response.ok) throw new Error('Example unavailable. Retry or upload a CSV.');
      const blob = await response.blob();
      const blocked = id === 'multi' || id === 'rare';
      const real = id === 'hillstrom';
      const selected = new File([blob], real ? 'hillstrom.csv' : `simulated-${id}.csv`, {type: 'text/csv'});
      setFile(selected);
      setAnalysisMode(blocked || real ? 'multi-arm' : 'two-arm');
      setControlArm(real ? 'No E-Mail' : 'Control');
      setExpectedArmAllocation(blocked ? '{"Control":0.3333333333333333,"A":0.3333333333333333,"B":0.3333333333333333}' : '');
      setAllocationDesign(blocked ? 'blocked_fixed_size' : 'independent');
      setAlpha('0.05'); setAllocation('0.5'); setExpectedAllocationByStratum('');
      setMultiArmRates(''); setRandomizationEnabled(id === 'rare');
      setRandomizationMethod('auto'); setRandomizationResamples('999');
      setSensitivityEnabled(id === 'missing'); setControlMissingRate('10'); setTreatmentMissingRate('15');
      setExample(id); setApiState('online');
      if (inputRef.current) inputRef.current.value = '';
      if (instant && id === 'healthy') {
        const body = new FormData();
        body.append('file', selected);
        setReport(await submitAudit(new URLSearchParams({
          alpha:'0.05', expected_allocation_ratio:'0.5', allocation_design:'independent'
        }), body));
        return;
      }
      document.querySelector<HTMLSelectElement>('#settings select')?.focus({preventScroll:true});
      document.getElementById('settings')?.scrollIntoView({block:'start'});
     } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load example.');
      requestAnimationFrame(()=>document.querySelector('[role=alert]')?.scrollIntoView({block:'center'}));
    }
    finally { setLoadingDemo(false); }
  }

  const selectFile = (next: File | null) => {
    if (busy || loadingDemo) return;
    if (inputRef.current) inputRef.current.value = '';
    if (example) {
      setRandomizationEnabled(false); setSensitivityEnabled(false);
      setExpectedArmAllocation(''); setMultiArmRates(''); setExpectedAllocationByStratum('');
      setControlArm(''); setAllocationDesign('independent');
    }
    setExample(''); setError(''); setReport(null);
    if (!next) { setFile(null); return; }
    if (!next.name.toLowerCase().endsWith('.csv')) { setError('Choose a .csv file.'); setFile(null); return; }
    if (next.size > uploadLimit) { setError('File exceeds the configured upload limit.'); setFile(null); return; }
    setFile(next);
  };

  async function runAudit() {
    if (!file) { setError('Select a CSV file first.'); return; }

    if (analysisMode === 'multi-arm') {
      if (!controlArm.trim()) { setError('Enter the exact control arm label from assigned_arm.'); return; }
      const body = new FormData(); body.append('file', file);
      const params = new URLSearchParams({ alpha, control_arm: controlArm.trim(), allocation_design: allocationDesign });
      try {
        if (expectedArmAllocation.trim()) {
          const allocationObject = JSON.parse(expectedArmAllocation);
          if (!allocationObject || Array.isArray(allocationObject) || typeof allocationObject !== 'object') throw new Error('Expected allocation must be a JSON object mapping every arm label to its planned share (proportions that sum to 1).');
          params.set('expected_arm_allocation', JSON.stringify(allocationObject));
        }
        if (randomizationEnabled) {
          const resamples = Number(randomizationResamples);
          if (!Number.isInteger(resamples) || resamples < 1 || resamples > 1000000) {
            throw new Error('Randomization resamples must be an integer between 1 and 1,000,000.');
          }
          params.set('randomization_inference', 'true');
          params.set('randomization_method', randomizationMethod);
          params.set('randomization_resamples', String(resamples));
        }
        if (multiArmRates.trim()) {
          const ratesObject = JSON.parse(multiArmRates);
          if (!ratesObject || Array.isArray(ratesObject) || typeof ratesObject !== 'object') throw new Error('Missing-outcome assumptions must be a JSON object mapping every arm label to a probability between 0 and 1.');
          params.set('missing_conversion_rates', JSON.stringify(ratesObject));
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Invalid multi-arm JSON settings.');
        return;
      }
      setBusy(true); setError(''); setReport(null);
      try {
        setReport(await submitAudit(params, body)); setApiState('online');
      } catch (e) {
        setError(e instanceof Error && e.name === 'TimeoutError' ? 'Analysis timed out. Reduce rows or resamples and retry.' : e instanceof Error ? e.message : 'Unexpected error.');
      } finally { setBusy(false); }
      return;
    }

    let controlRate: number | undefined;
    let treatmentRate: number | undefined;
    if (sensitivityEnabled) {
      controlRate = Number(controlMissingRate);
      treatmentRate = Number(treatmentMissingRate);
      if (controlMissingRate.trim() === '' || treatmentMissingRate.trim() === '') {
        setError('Enter an assumed missing-outcome conversion rate for both control and treatment.');
        return;
      }
      if (!Number.isFinite(controlRate) || !Number.isFinite(treatmentRate)
        || controlRate < 0 || controlRate > 100 || treatmentRate < 0 || treatmentRate > 100) {
        setError('Sensitivity assumptions must both be between 0 and 100 percent.');
        return;
      }
    }

    const body = new FormData(); body.append('file', file);
    const params = new URLSearchParams({ alpha, expected_allocation_ratio: allocation, allocation_design: allocationDesign });
    if (['stratified_independent','blocked_fixed_size'].includes(allocationDesign) && expectedAllocationByStratum.trim()) {
      try {
        const allocationObject = JSON.parse(expectedAllocationByStratum);
        if (!allocationObject || Array.isArray(allocationObject) || typeof allocationObject !== 'object') {
          throw new Error('Expected allocation by stratum must be a JSON object mapping every stratum label to a treatment share.');
        }
        params.set('expected_allocation_by_stratum', JSON.stringify(allocationObject));
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Invalid per-stratum allocation JSON.');
        return;
      }
    }
    setBusy(true); setError(''); setReport(null);
    if (sensitivityEnabled && controlRate !== undefined && treatmentRate !== undefined) {
      params.set('control_missing_conversion_rate', String(controlRate / 100));
      params.set('treatment_missing_conversion_rate', String(treatmentRate / 100));
    }
    try {
      setReport(await submitAudit(params, body)); setApiState('online');
    } catch (e) {
      setError(e instanceof Error && e.name === 'TimeoutError' ? 'Analysis timed out. Reduce rows or resamples and retry.' : e instanceof Error ? e.message : 'Unexpected error.');
    } finally { setBusy(false); }
  }

  function downloadReport() {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob); const a = document.createElement('a');
    a.href = url; a.download = `${report.file_name.replace(/\.csv$/i, '')}-audit-report.json`; a.click(); URL.revokeObjectURL(url);
  }

  return <div className="shell">
    <header className="topbar"><a className="brand" href="#top" aria-label="Experiment Reliability"><span className="brand-icon"><Activity size={19}/></span> Experiment Reliability</a>
      <nav><a href="#examples">Examples</a><a href="#settings">Setup</a>{report && <a href="#results">Results</a>}<a href="#methods">Methods</a></nav>
      <div className="api-indicator"><span className={`api-dot ${apiState}`} />API {apiState}</div></header>
    <main id="top">
      <section className="hero"><div><div className="eyebrow">Experiment workspace</div>
        <h1>Check your experiment results</h1>
        <p>Check assignment quality, measure conversion lift and assess missing-data risk.</p></div>
        <div className="actions"><button className="demo" disabled={busy || loadingDemo} onClick={()=>loadDemo('healthy',true)}><Play size={16}/>{loadingDemo ? 'Loading…' : 'Try Live Demo'}</button>
        <a href="#settings">Upload CSV</a></div>
      </section>
      <div className="layout">
      <aside className="examples" id="examples"><h2>Example library</h2><p>Choose a scenario to load its audit settings.</p>
        <div className="eyebrow">Simulated datasets</div>
        {demos.filter(d => d.id !== 'hillstrom' || showHillstrom).map(({id,title,detail,Icon}) => <div key={id}>
          {id === 'hillstrom' && <div className="eyebrow">Real-world dataset</div>}
          <button aria-pressed={example===id} disabled={busy || loadingDemo} onClick={()=>loadDemo(id)}>
            <Icon size={19}/><span>{title}<small>{detail}</small></span><ArrowRight size={16}/>
          </button>
        </div>)}
        <p role="status">{loadingDemo ? 'Loading example…' : example ? 'Dataset loaded. Review settings and run the audit.' : ''}</p>
      </aside>
      <fieldset aria-label="Audit settings" id="settings" disabled={busy || loadingDemo} className="workspace" onChange={()=>setReport(null)}>
        <div className="section-heading"><div><span className="step">01</span><h2>Audit setup</h2></div><span className="muted">CSV · Up to {Number((uploadLimit/1048576).toFixed(2))} MiB</span></div>
        <div className={`dropzone ${file ? 'has-file' : ''}`} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); selectFile(e.dataTransfer.files[0] || null); }} onClick={() => inputRef.current?.click()} role="button" tabIndex={0} onKeyDown={e => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); inputRef.current?.click(); } }}>
          <input ref={inputRef} type="file" accept=".csv,text/csv" hidden onChange={e => selectFile(e.target.files?.[0] || null)}/>
          {file ? <><span className="upload-icon success"><FileSpreadsheet size={25}/></span><strong>{file.name}</strong><span>{(file.size / 1024).toFixed(1)} KB · Ready to analyze</span><button className="remove-file" onClick={e => { e.stopPropagation(); selectFile(null); if (inputRef.current) inputRef.current.value = ''; }} aria-label="Remove file"><X size={16}/></button></> : <><span className="upload-icon"><UploadCloud size={26}/></span><strong>Drop your experiment CSV here</strong><span>or <em>browse files</em> on your computer</span></>}
        </div>
        <div className="settings analysis-mode"><label>Experiment design<select value={analysisMode} onChange={e => { setAnalysisMode(e.target.value as 'two-arm' | 'multi-arm'); setReport(null); setError(''); }}><option value="two-arm">Two-arm experiment</option><option value="multi-arm">Multi-arm (3+ arms)</option></select></label></div>
        {analysisMode === 'multi-arm' ? <>
          <div className="schema"><ShieldCheck size={16}/><span><b>Required:</b> <code>assigned_arm</code>, <code>converted</code> · <b>Optional:</b> <code>exposed_arm</code>, <code>stratum</code> (required for stratified or blocked designs), <code>participant_id</code> (enables randomized-unit integrity checks). Include at least three distinct arm labels.</span></div>
          <div className="settings multi-arm-settings"><label>Control arm label<input value={controlArm} onChange={e => setControlArm(e.target.value)} placeholder="Exact label from assigned_arm"/></label><label>Significance level (α)<select value={alpha} onChange={e => setAlpha(e.target.value)}><option value="0.05">0.05 (5%)</option><option value="0.01">0.01 (1%)</option><option value="0.10">0.10 (10%)</option></select></label><label>Randomization design<select value={allocationDesign} onChange={e => { setAllocationDesign(e.target.value as typeof allocationDesign); setReport(null); }}><option value="independent">Independent multinomial assignment</option><option value="fixed_size">Fixed total arm counts</option><option value="stratified_independent">Stratified independent</option><option value="blocked_fixed_size">Blocked fixed counts</option></select></label><label>Planned allocation shares (JSON, optional)<textarea rows={3} value={expectedArmAllocation} onChange={e => setExpectedArmAllocation(e.target.value)} placeholder={'{"No E-Mail":0.3333,"Mens E-Mail":0.3333,"Womens E-Mail":0.3334}'} /></label><label className="wide-field">Missing-outcome conversion assumptions (JSON, optional)<textarea rows={3} value={multiArmRates} onChange={e => setMultiArmRates(e.target.value)} placeholder={'{\"No E-Mail\":0.25,\"Mens E-Mail\":0.35,\"Womens E-Mail\":0.40}'} /></label><div className="sensitivity-config wide-field">
            <label className="sensitivity-toggle">
              <input type="checkbox" checked={randomizationEnabled} onChange={e => setRandomizationEnabled(e.target.checked)}/>
              <span><b>Run design-preserving randomization inference</b><small>Optional · conditional omnibus Fisher sharp-null test; requires fully observed binary outcomes</small></span>
            </label>
            {randomizationEnabled && <div className="settings sensitivity-inputs">
              <label>Inference method<select value={randomizationMethod} onChange={e => setRandomizationMethod(e.target.value as typeof randomizationMethod)}>
                <option value="auto">Auto · exact if feasible</option>
                <option value="exact">Exact enumeration</option>
                <option value="monte_carlo">Monte Carlo</option>
              </select></label>
              <label>Monte Carlo resamples<input type="number" min="1" max="1000000" step="1" value={randomizationResamples} onChange={e => setRandomizationResamples(e.target.value)} disabled={randomizationMethod === 'exact'}/></label>
              <p className="sensitivity-help">Exact enumeration is capped at 100,000 assignments by default. Fixed-size designs condition on observed arm counts; confirm those counts match the experiment protocol.</p>
            </div>}
          </div>
          <p className="sensitivity-help wide-field">{allocationDesign === 'independent' ? 'Uses a multinomial goodness-of-fit test across all assigned arms.' : allocationDesign === 'fixed_size' ? 'Compares observed arm counts with exact planned counts derived from the supplied shares; no p-value is calculated.' : allocationDesign === 'stratified_independent' ? 'Requires a nonblank stratum column and tests allocation conditionally within each stratum.' : 'Requires a nonblank stratum column and checks exact planned arm counts within every block; no p-value is calculated.'} Allocation shares must sum to 1. Missing-outcome assumptions must provide a probability from 0 to 1 for every arm. Leave empty to skip that optional analysis.</p></div>
        </> : <>
          <div className="schema"><ShieldCheck size={16}/><span><b>Required columns:</b> <code>assigned_treatment</code>, <code>converted</code> · <b>Optional:</b> <code>exposed_treatment</code>, <code>stratum</code> (required for stratified or blocked designs), <code>participant_id</code> (enables randomized-unit integrity checks)</span></div>
          <div className="settings allocation"><label>Allocation (test vs control) <select value={allocation} onChange={e => setAllocation(e.target.value)}><option value="0.5">50% vs 50%</option><option value="0.1">10% vs 90%</option><option value="0.2">20% vs 80%</option><option value="0.3">30% vs 70%</option><option value="0.4">40% vs 60%</option></select></label><label>Significance level (α) <select value={alpha} onChange={e => setAlpha(e.target.value)}><option value="0.05">0.05 (5%)</option><option value="0.01">0.01 (1%)</option><option value="0.10">0.10 (10%)</option></select></label><label>Randomization design<select value={allocationDesign} onChange={e => { setAllocationDesign(e.target.value as typeof allocationDesign); setReport(null); }}><option value="independent">Independent Bernoulli</option><option value="fixed_size">Fixed total arm counts</option><option value="stratified_independent">Stratified independent</option><option value="blocked_fixed_size">Blocked fixed counts</option></select></label>{(allocationDesign === 'stratified_independent' || allocationDesign === 'blocked_fixed_size') && <label className="wide-field">Planned treatment shares by stratum (JSON, optional)<textarea rows={2} value={expectedAllocationByStratum} onChange={e => setExpectedAllocationByStratum(e.target.value)} placeholder={'{"East":0.75,"West":0.25}'}/><small>Provide every exact stratum label. When supplied, these shares override the overall ratio for the allocation audit.</small></label>}</div><p className="sensitivity-help">{allocationDesign === 'independent' ? 'Uses an exact binomial allocation test under independent Bernoulli assignment.' : allocationDesign === 'fixed_size' ? 'Compares observed total arm counts with deterministic planned counts; no p-value is calculated.' : allocationDesign === 'stratified_independent' ? 'Requires a nonblank stratum column; exact binomial p-values are combined across independent strata.' : 'Requires a nonblank stratum column; exact planned arm counts are checked within each block with no p-value.'}</p>
          <div className="sensitivity-config"><label className="sensitivity-toggle"><input type="checkbox" checked={sensitivityEnabled} onChange={e => setSensitivityEnabled(e.target.checked)}/><span><b>Run missing-outcome sensitivity analysis</b><small>Optional · evaluates alternative conversion assumptions for missing participants</small></span></label>{sensitivityEnabled && <div className="settings sensitivity-inputs"><label>Assumed conversion among missing control outcomes (%)<input type="number" min="0" max="100" step="1" inputMode="decimal" placeholder="e.g. 20" value={controlMissingRate} onChange={e => setControlMissingRate(e.target.value)}/></label><label>Assumed conversion among missing treatment outcomes (%)<input type="number" min="0" max="100" step="1" inputMode="decimal" placeholder="e.g. 35" value={treatmentMissingRate} onChange={e => setTreatmentMissingRate(e.target.value)}/></label><p className="sensitivity-help">These are analyst-specified assumptions, not values inferred from the observed data. Both are required to run the analysis.</p></div>}</div>
        </>}
        {example === 'hillstrom' && <p className="tipping-note">Local Hillstrom example. Exposure and planned allocation are unverified. The pooled model assumes independent assignment.</p>}
        {error && <div role="alert" className="error"><CircleAlert size={17}/>{error}</div>}
        <button className="primary" onClick={runAudit} disabled={!file || busy} aria-busy={busy}>{busy ? <><span className="spinner"/> Analyzing experiment…</> : <>Run experiment audit <span>→</span></>}</button>
        {apiState === 'offline' && <p className="api-help">The service is unreachable. Check your connection and retry.</p>}
      </fieldset></div>
      <Methods/>
      {report && <section id="results" ref={results} tabIndex={-1} className="results" aria-live="polite">
        <div className="result-heading"><div><div className="eyebrow">Audit results</div><h2>{demos.find(d=>d.id===example)?.title ?? report.file_name}</h2>
          {example && <span className="muted">{example==='hillstrom'?'Real-world':'Simulated'} · {report.file_name}</span>}<p>{report.rows_received.toLocaleString()} rows analyzed · {report.missing_outcomes.toLocaleString()} missing outcomes</p></div><div className="actions"><a href="#settings">Edit setup</a><button className="secondary" onClick={downloadReport}><ArrowDownToLine size={16}/> Export JSON</button></div></div>
        <ReportContent report={report} localStudy={example==='hillstrom'}/>
      </section>}
      <footer><span>Experiment Reliability | Experimentation Analytics Platform</span><span>Transparent inference. No automatic ship / no-ship decisions.</span></footer>
    </main>
  </div>;
}

function Metric({ label, value, sub }: { label: string; value: string; sub: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong><small>{sub}</small></div>;
}


type ArmRow = {name:string; assigned:number; observed:number; missing:number; rate:number; control:boolean};

function Comparison({rows, missing, standardized}: {rows:ArmRow[]; missing:boolean; standardized:boolean}) {
  const total = rows.reduce((sum,r)=>sum+r.assigned,0);
  const charts = [
    {title:standardized ? 'Standardized conversion' : 'Observed conversion', value:(r:ArmRow)=>r.observed ? r.rate : null},
    {title:'Share of assignments', value:(r:ArmRow)=>total ? r.assigned/total : null},
    ...(missing ? [{title:'Missing outcomes by arm', value:(r:ArmRow)=>r.assigned ? r.missing/r.assigned : null}] : [])
  ];
  return <div className="charts">{charts.map(chart=>
    <figure key={chart.title}>
      <figcaption><ChartColumn size={16}/>{chart.title}</figcaption>
      {rows.map(r=>{
        const value=chart.value(r);
        const label=value===null ? 'Unavailable' : pct(value);
        const counts=r.assigned.toLocaleString()+' assigned · '+r.observed.toLocaleString()+' observed · '+r.missing.toLocaleString()+' missing';
        return <div className="bar" key={r.name} title={counts}>
          <span>{r.name}</span><svg aria-hidden="true" width="100%" height="10">
            <rect width="100%" height="10" fill="#e6eef4" rx="3"/>
            {value!==null && <rect width={100*value+'%'} height="10" rx="3" fill={r.control?'#36567a':'#078478'}/>}
          </svg><b>{label}</b>
        </div>;
      })}
    </figure>)}</div>;
}

function Overview({report}:{report:AuditReport}) {
  const a=report.inference;
  const m=report.multi_arm_analysis;
  const missing=report.missing_outcomes;
  const common=<>
    <Metric label="Participants (rows)" value={report.rows_received.toLocaleString()} sub="Unique participants not assumed"/>
    <Metric label="Missing outcome rate" value={pct(missing/report.rows_received)} sub={missing.toLocaleString()+' missing outcomes'}/>
  </>;
  const limitation=missing ? ' Missing outcomes can change the direction or size of the estimate.' : '';
  if (m) {
    const status=m.omnibus.reliability?.status;
    const blocked=m.omnibus.method==='degenerate_no_outcome_variation' || m.omnibus.test_status?.startsWith('degenerate') || m.design_inference_status==='not_estimable' || status==='unavailable' || status==='degenerate' || m.omnibus.p_value===null;
    const rows=m.arms.map(r=>({name:r.arm,assigned:r.assigned_n,observed:r.observed_n,missing:r.missing_n,
      rate:r.standardized_conversion_rate ?? r.conversion_rate, control:r.arm===m.control_arm}));
    return <>
      <p className="interpret"><b>Across arms · </b>{blocked ? 'No informative omnibus test is available.' :
        status==='caution' ? 'Treat the omnibus result with caution.' :
        m.omnibus.significant ? 'The omnibus test detects a difference, without identifying which arms differ.' :
        'The omnibus result is not significant. Equivalence is unproven.'}{!blocked && ' Compare marginal intervals and use Holm p-values for planned comparisons.'}{limitation}</p>
      <div className="metric-grid kpis">{common}
        <Metric label="Assigned arms" value={String(rows.length)} sub={'Control · '+m.control_arm}/>
        <Metric label="Omnibus p-value" value={blocked?'Unavailable':pText(m.omnibus.p_value)} sub={status ?? m.omnibus.method.replaceAll('_',' ')}/>
      </div>
      <Comparison rows={rows} missing={!!missing} standardized={m.design_inference_status==='estimated'}/>
    </>;
  }
  if (!a) return <p>Inference unavailable.</p>;
  const standardized=a.design_inference_status==='estimated';
  const rows:ArmRow[]=[
    {name:'Control',assigned:a.control_assigned_n,observed:a.control_n,missing:a.control_missing_n,rate:a.control_rate,control:true},
    {name:'Treatment',assigned:a.treatment_assigned_n,observed:a.treatment_n,missing:a.treatment_missing_n,rate:a.treatment_rate,control:false}
  ];
  const effect=a.complete_case_effect;
  const lift=a.control_rate>0 ? effect/a.control_rate : null;
  const constant=a.control_rate===a.treatment_rate && [0,1].includes(a.control_rate);
  const available=a.design_inference_status!=='not_estimable' && !constant && Number.isFinite(a.p_value);
  const bounds=a.missing_outcome_bounds;
  const interval=available && a.ci_low!==null && a.ci_high!==null;
  return <>
    <p className="interpret"><b>Effect summary · </b>
      {effect===0 ? 'Observed rates match.' : 'Treatment conversion is '+pp(Math.abs(effect)).slice(1)+(effect>0?' higher':' lower')+' than control.'}
      {!available ? ' No informative test is available.' : a.significant ? ' The difference is statistically significant at the selected level.' : ' The difference is not statistically significant. This does not establish equivalence.'}
      {interval && a.ci_low! <= 0 && a.ci_high! >= 0 && ' The interval includes zero.'}{limitation}
    </p>
    <div className="metric-grid kpis">
      {common}
      {rows.map(r=><Metric key={r.name} label={(standardized?'Standardized ':'')+r.name+' conversion'} value={pct(r.rate)}
        sub={(r.control?a.control_conversions:a.treatment_conversions)+' / '+r.observed+' observed'+(standardized?' · crude '+pct(r.control?a.control_crude_rate ?? r.rate:a.treatment_crude_rate ?? r.rate):'')}/>)}
      <Metric label="Absolute effect" value={pp(effect)} sub={a.estimate_label}/>
      <Metric label="Relative observed lift" value={lift===null?'Undefined':(lift>0?'+':'')+pct(lift)} sub={lift===null?'Control rate is zero':'Relative to control'}/>
      <Metric label="P-value" value={available?pText(a.p_value):'Unavailable'} sub={'α = '+a.alpha.toFixed(2)}/>
      <Metric label={Math.round(100*(1-a.alpha))+'% confidence interval'} value={interval?ciText(a.ci_low,a.ci_high):'Unavailable'} sub="Percentage points"/>
    </div>
    <Comparison rows={rows} missing={!!missing} standardized={standardized}/>
    {interval && <Interval label="Treatment minus control" effect={effect} low={a.ci_low} high={a.ci_high} alpha={a.alpha}/>}
    <p className="muted">{rows.map(r=>r.name+' · '+r.assigned+' assigned, '+r.missing+' missing').join(' / ')}. Missing-outcome bounds {pp(bounds.lower)} to {pp(bounds.upper)} (extreme scenarios).</p>
  </>;
}

export function Methods() {
  return <details id="methods" className="boundary"><summary>Methods and research limitations</summary>
      <p>Wald inference can reject too often with rare outcomes. The optional Fisher test asks whether any individual outcome would change under reassignment. It cannot replace a weighted average-effect test. Universal sparse weighted weak-null calibration remains unresolved. The restricted bootstrap is exploratory and unavailable here.</p></details>;
}

export function ReportContent({report, localStudy=false}: {report:AuditReport; localStudy?:boolean}) {
  return <>
    {report.multi_arm_analysis?.omnibus.reliability &&
      ['caution','degenerate','unavailable'].includes(report.multi_arm_analysis.omnibus.reliability.status) &&
      <div className="tipping-note" role="note"><b>Omnibus inference: {report.multi_arm_analysis.omnibus.reliability.status}</b>
        <p>Review the method limitations below. Data quality checks do not establish statistical reliability.</p></div>}
    <div className={`status-banner ${report.overall_status}`}><div className="status-symbol">{report.overall_status === 'no_major_issues_detected' ? <CheckCircle2/> : <CircleAlert/>}</div><div><strong>{statusLabel(report.overall_status)}</strong><p>{report.interpretation}</p>
      {report.second_opinion?.comparisons.some(c=>c.direction_reversal) &&
        <p className="tipping-note">The crude and standardized effects differ in direction. Review the estimator comparison before interpreting lift.</p>}
      {report.participant_unit_audit?.status==='detected' && <p>{report.participant_unit_audit.interpretation}</p>}
      {localStudy && <p>Exposure and planned allocation are unverified. Independent assignment is assumed.</p>}</div></div>

    {report.multi_arm_analysis ? <>
      <Overview report={report}/><MultiArmResults analysis={report.multi_arm_analysis}/>
      <div className="section-heading findings-heading"><div><span className="step">03</span><h2>Diagnostic findings</h2></div><span className="muted">{report.detected_finding_count} flagged · {report.not_run_finding_count} not run</span></div>
      <div className="finding-list">{findings(report)}</div>
    </> : report.inference ? <>
    <Overview report={report}/>
    {report.inference.design_inference_status === 'not_estimable' && <div className="tipping-note"><b>Design-adjusted inference unavailable</b><p>{report.inference.design_inference_note} Pooled results are descriptive only. No adjusted test is available.</p></div>}
    <details className="technical"><summary>Inference method and assumptions</summary> {report.inference.test_method.replaceAll('_', ' ')} · {report.inference.inference_note ?? 'The estimate, test, and confidence interval use observed outcomes grouped by randomized assignment.'} Missing-outcome bounds use all randomized participants and extreme assumptions about missing binary outcomes; they are not confidence limits.</details>
    <div className="section-heading findings-heading"><div><span className="step">03</span><h2>Diagnostic findings</h2></div><span className="muted">{report.detected_finding_count} flagged · {report.not_run_finding_count} not run</span></div>
    <div className="finding-list">{findings(report)}</div>
    {report.sensitivity_analysis && <SensitivityResults analysis={report.sensitivity_analysis}/>}
    </> : null}
    <details className="technical"><summary>Participant integrity, estimator checks and reproducibility</summary>
      <ReliabilityEvidence report={report}/>
      <code>{report.reproducibility_manifest?.dataset_sha256}</code>
    </details>
    <details className="technical"><summary>Interpretation limitations</summary><p>{report.decision_guidance} An audit status does not prove an experiment valid or invalid. Diagnostics are screening signals and should be interpreted in the context of the randomization design and data collection process.</p></details>
    <div className="privacy"><ShieldCheck size={16}/>{report.privacy}</div>
  </>;
}
