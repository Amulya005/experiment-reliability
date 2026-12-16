"""Recompute diagnostics without changing the original generated reports."""
from pathlib import Path

import numpy as np
import pandas as pd

from .rare_validation import rates


def summarize(g):
    p = g.global_wald_p_value
    row = dict(count=len(g), missing=p.isna().sum())
    for a in [.05,.01]:
        rates(row, str(a), p<a)
    if 'estimated_cov_aa' not in g:
        return row
    b = g[['treatment_a_effect','treatment_b_effect']].to_numpy()
    v = g[['estimated_cov_aa','estimated_cov_ab','estimated_cov_ab',
           'estimated_cov_bb']].to_numpy().reshape(-1,2,2)
    full = g.global_wald_rank.to_numpy()==2
    row['deficient'] = (~full).sum()
    row['zero_arm'] = g.zero_event_arms.gt(0).mean()
    if len(g)>1:
        emp = np.cov(b.T)
        for i,j in [(0,0),(0,1),(1,1)]:
            row[f'emp{i}{j}'] = emp[i,j]
            row[f'est{i}{j}'] = v[:,i,j].mean()
        for i in range(2):
            row[f'bias{i}'] = b[:,i].mean()
            row[f'mcse{i}'] = np.sqrt(emp[i,i]/len(g))
    if full.sum()>2:
        b,v = b[full],v[full]
        se = np.sqrt(v.diagonal(axis1=1,axis2=2))
        z = b/se
        row.update(corr=np.corrcoef(z.T)[0,1], fitted=(v[:,0,1]/se.prod(1)).mean(),
                   cond95=np.quantile(np.linalg.cond(v),.95),
                   q95=g.global_wald_statistic[full].quantile(.95))
        for i in range(2):
            row[f'z{i}'] = z[:,i].mean()
            row[f'var{i}'] = z[:,i].var(ddof=1)
            row[f'selection{i}'] = b[:,i].mean()*(1/se[:,i]).mean()
            row[f'studentization{i}'] = row[f'z{i}']-row[f'selection{i}']
    return row


if __name__ == '__main__':
    rows = []
    for name in ['baseline-sweep','wald-reproduction']:
        path = Path('reports/generated/rare-event-'+name)/'multi_arm_design_aware_calibration_raw.csv'
        data = pd.read_csv(path)
        for key,g in data[data.scenario_id.str.contains('_global_null_')].groupby('scenario_id'):
            rows.append(dict(source=name, scenario=key, band='all', **summarize(g)))
            if 'total_conversions' in g:
                for band,h in g.groupby(pd.cut(g.total_conversions,
                        [-1,5,10,20,40,80,160,np.inf]), observed=True):
                    rows.append(dict(source=name, scenario=key, band=str(band), **summarize(h)))
    pd.DataFrame(rows).to_csv('reports/rare_recalculation.csv', index=False)
