import { useEffect, useState } from 'react';
import { Activity, ArrowDownToLine, ArrowUpRight, CheckCircle2 } from 'lucide-react';
import { Methods, ReportContent, simulations } from './App';
import type { AuditReport } from './types';

const repository = 'https://github.com/Amulya005/experiment-reliability';

export default function Pages() {
  const [scenario, select] = useState(simulations[0]);
  const [report, setReport] = useState<AuditReport>();
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const url = import.meta.env.BASE_URL + 'reports/' + scenario.id + '.json';

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(url, {signal: controller.signal});
        if (!response.ok) throw new Error();
        const data: AuditReport = await response.json();
        if (data.file_name !== 'simulated-' + scenario.id + '.csv' ||
            !data.reproducibility_manifest) throw new Error();
        if (!controller.signal.aborted) setReport(data);
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }
    void load();
    return () => controller.abort();
  }, [url, scenario, retry]);

  return <div className="shell portfolio" id="top">
    <header className="topbar">
      <a className="brand" href="#top"><span className="brand-icon"><Activity size={19}/></span>Experiment Reliability</a>
      <nav><a href="#examples">Scenarios</a><a href="#results">Results</a><a href="#methods">Methods</a></nav>
      <a className="source" href={repository}>GitHub <ArrowUpRight size={15}/></a>
    </header>
    <main>
      <section className="hero">
        <div><div className="eyebrow">Precomputed simulation results</div>
          <h1>Explore experiment reliability</h1>
          <p>Compare six simulated experiments. See how allocation, exposure and missing outcomes affect the interpretation of conversion lift.</p>
        </div>
        <div className="local-guide">Uploads and custom calculations require the full application.
          <a href={repository + '#try-it-locally'}>Run locally with Docker <ArrowUpRight size={15}/></a>
        </div>
      </section>
      <section id="examples" aria-label="Simulated scenarios" className="scenarios">
        {simulations.map(item => <button key={item.id} aria-pressed={item===scenario}
          onClick={()=>{
            if (item===scenario) {
              document.getElementById('results')?.focus();
              return;
            }
            setReport(undefined);
            setFailed(false);
            select(item);
            document.getElementById('results')?.focus();
          }}>
          <item.Icon size={20}/><span>{item.title}<small>{item.detail}</small></span>
          {item===scenario && <CheckCircle2 size={17}/>}
        </button>)}
      </section>
      <section id="results" className="results" tabIndex={-1} aria-live="polite">
        <div className="result-heading">
          <div><div className="eyebrow">Precomputed simulation</div>
            <h2>{scenario.title}</h2>
            {report && <p>{report.rows_received.toLocaleString()} rows analyzed · {report.missing_outcomes} missing outcomes</p>}
          </div>
          <div className="actions"><a href="#examples">Change scenario</a>
            {report && <a className="secondary" href={url} download={'simulated-'+scenario.id+'-audit-report.json'}>
              <ArrowDownToLine size={16}/>Export JSON</a>}
          </div>
        </div>
        {failed ? <div role="alert" className="error">Report unavailable.
          <button className="secondary" onClick={()=>{ setFailed(false); setRetry(n=>n+1); }}>Retry</button>
        </div> : report ? <ReportContent key={scenario.id} report={report}/> : <p role="status">Loading report…</p>}
      </section>
      <Methods/>
    </main>
    <footer><span>Experiment Reliability · Experimentation Analytics Platform</span>
      <a href={repository}>Source on GitHub <ArrowUpRight size={15}/></a></footer>
  </div>;
}
