"""Implement prompt/Q1e_prompt.md. Run from any directory with Python 3.9+.

Local Ken French files report percentage points. Internally all returns are
monthly decimal returns; output PC series retain decimals, alpha tables use %.
HAC follows the inspected Pset2 score-vector implementation; see methodology.txt.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import platform
import re
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import statsmodels
import statsmodels.api as sm
from statsmodels.stats.sandwich_covariance import cov_hac

ROOT = Path(__file__).resolve().parents[1]
PCS = ['PC1', 'PC2', 'PC3']


def read_monthly(path, title=None):
    """Find the requested header, then consume ONLY consecutive YYYYMM rows."""
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    start = 0
    if title is not None:
        matches = [i for i, line in enumerate(lines) if line.strip() == title]
        if len(matches) != 1:
            raise ValueError(f'{path}: expected exactly one section titled {title!r}')
        start = matches[0] + 1
    header_index = None
    for i in range(start, len(lines)):
        cells = next(csv.reader([lines[i]]))
        if title is not None:
            is_header = len(cells) == 26 and not cells[0].strip()
        else:
            is_header = [x.strip() for x in cells] == ['', 'Mkt-RF', 'SMB', 'HML', 'RF']
        if is_header:
            header_index = i
            break
    if header_index is None:
        raise ValueError(f'{path}: monthly header not found')
    rows = []
    for line in lines[header_index + 1:]:
        cells = next(csv.reader([line]))
        if not cells or not re.fullmatch(r'\d{6}', cells[0].strip()):
            break
        if len(cells) != len(next(csv.reader([lines[header_index]]))):
            raise ValueError(f'{path}: malformed monthly row {cells[0]}')
        rows.append(line)
    if not rows:
        raise ValueError(f'{path}: no monthly observations after header')
    frame = pd.read_csv(io.StringIO('\n'.join([lines[header_index]] + rows)), index_col=0)
    frame.columns = frame.columns.str.strip()
    frame.index = pd.PeriodIndex(pd.to_datetime(frame.index.astype(str), format='%Y%m'), freq='M')
    frame.index.name = 'Month'
    if not frame.index.is_unique or not frame.index.is_monotonic_increasing:
        raise ValueError(f'{path}: duplicate or unordered months; no silent aggregation')
    if not np.all(np.diff(frame.index.asi8) == 1):
        raise ValueError(f'{path}: gaps in monthly sample; clarify HAC treatment')
    frame = frame.apply(pd.to_numeric, errors='raise')
    values = frame.to_numpy()
    if np.isin(values, [-99.99, -999]).any() or not np.isfinite(values).all():
        raise ValueError(f'{path}: missing/sentinel data; specify treatment before continuing')
    return frame / 100.0


def nw94_score_hac(scores):
    """Port Pset2 moment_hac + newey_west_1994, independent of sibling repo.

    Equal unit weights on ALL score columns, including intercept, select one L.
    Pilot and final lags: ceiling. Center scores; denominator T-lag; no
    prewhitening or finite-sample correction. Fail rather than repair a bad HAC.
    """
    centered = scores - scores.mean(axis=0)
    n = len(scores)
    projection = centered.sum(axis=1)
    pilot = min(math.ceil(4 * (n / 100.0) ** (2 / 9)), n - 1)
    acov = np.array([np.dot(projection[j:], projection[:n-j]) / (n-j)
                     for j in range(pilot + 1)])
    s0 = float(acov[0] + 2 * acov[1:].sum())
    s1 = float(2 * np.dot(np.arange(1, pilot + 1), acov[1:]))
    if not np.isfinite(s0) or abs(s0) < 1e-14:
        raise ValueError('Undefined NW94 pilot s0; no automatic bandwidth fallback')
    bandwidth = float(1.1447 * ((s1 / s0) ** 2 * n) ** (1 / 3))
    lag = min(math.ceil(bandwidth), n - 1)
    hac = np.einsum('ti,tj->ij', centered, centered) / n
    for ell in range(1, lag + 1):
        gamma = np.einsum('ti,tj->ij', centered[ell:], centered[:-ell]) / (n-ell)
        hac += (1 - ell / (lag + 1)) * (gamma + gamma.T)
    hac = (hac + hac.T) / 2
    if not np.isfinite(hac).all() or np.linalg.eigvalsh(hac).min() <= 0:
        raise ValueError('Non-positive HAC matrix under inherited T-lag convention')
    return hac, lag, dict(pilot=pilot, s0=s0, s1=s1, bandwidth=bandwidth,
                          projection_weights=[1.0] * scores.shape[1])


def regress(y, factors):
    z = sm.add_constant(factors, has_constant='add')
    fit = sm.OLS(y, z, missing='raise').fit()
    design = z.to_numpy()
    score = design * fit.resid.to_numpy()[:, None]
    n = len(z)
    np.testing.assert_allclose(score.mean(axis=0), 0, atol=1e-12, rtol=0)
    hac, lag, details = nw94_score_hac(score)
    q_inverse = np.linalg.inv(np.einsum('ti,tj->ij', design, design) / n)
    covariance = np.einsum('ij,jk,kl->il', q_inverse, hac, q_inverse) / n
    covariance = (covariance + covariance.T) / 2
    se = np.sqrt(np.diag(covariance))
    if not np.isfinite(se).all() or np.any(se <= 0):
        raise ValueError('Invalid HAC coefficient SE')
    # Independent reference: the conventional T-denominator score sandwich
    # must equal statsmodels' cov_hac at the SAME selected lag. This validates
    # score/bread scaling, not equality of the inherited T-lag estimator to it.
    conventional_meat = np.einsum('ti,tj->ij', score, score)
    for ell in range(1, lag + 1):
        cross = np.einsum('ti,tj->ij', score[ell:], score[:-ell])
        conventional_meat += (1 - ell / (lag + 1)) * (cross + cross.T)
    bread = fit.normalized_cov_params.to_numpy()
    np.testing.assert_allclose(np.einsum('ij,jk,kl->il', bread, conventional_meat, bread),
                               cov_hac(fit, nlags=lag, use_correction=False),
                               rtol=1e-9, atol=1e-15)
    rows = []
    for i, name in enumerate(z.columns):
        rows.append(dict(term='alpha' if name == 'const' else name,
                         coefficient=float(fit.params.iloc[i]), se_nw=float(se[i]),
                         t_nw=float(fit.params.iloc[i] / se[i]),
                         adj_r_squared=float(fit.rsquared_adj), n=n, hac_lag=lag))
    return rows, details


def make_table(results):
    rows = []
    for panel, terms in [('A: Market-factor regressions', ['alpha', 'Mkt-RF']),
                         ('B: FF3 regressions', ['alpha', 'Mkt-RF', 'HML', 'SMB'])]:
        model = 'Market' if panel.startswith('A') else 'FF3'
        subset = results[results.model == model]
        rows.append([panel, '', '', ''])
        for term in terms:
            values, ts = [], []
            for pc in PCS:
                r = subset[(subset.pc == pc) & (subset.term == term)].iloc[0]
                scale = 100 if term == 'alpha' else 1
                values.append(f'{r.coefficient * scale:.4f}')
                ts.append(f'({r.t_nw:.4f})')
            rows.append(['Alpha (% per month)' if term == 'alpha' else f'Beta: {term}'] + values)
            rows.append(['Newey-West t-statistic'] + ts)
        for label, field in [('Adjusted R-squared', 'adj_r_squared'),
                             ('Observations', 'n'), ('HAC lag', 'hac_lag')]:
            vals = [subset[subset.pc == pc].iloc[0][field] for pc in PCS]
            rows.append([label] + [f'{v:.4f}' if field == 'adj_r_squared' else str(int(v)) for v in vals])
    return pd.DataFrame(rows, columns=['Statistic'] + PCS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'results/q1e')
    args = parser.parse_args()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / 'methodology.txt').write_text(Path(__file__).with_name('q1e_methodology.txt').read_text())
    paths = [ROOT / 'data/25_Portfolios_5x5.csv', ROOT / 'data/F-F_Research_Data_Factors.csv']
    portfolios = read_monthly(paths[0], 'Average Value Weighted Returns -- Monthly')
    factors = read_monthly(paths[1])
    months = portfolios.index.intersection(factors.index).sort_values()
    expected = pd.period_range('1926-07', '2026-09', freq='M')
    for label, index in [('portfolio', portfolios.index), ('factor', factors.index), ('overlap', months)]:
        if not index.equals(expected):
            raise ValueError(f'{label} sample differs from specified 1926-07..2026-09; review specification')
    portfolios, factors = portfolios.loc[months], factors.loc[months]
    if portfolios.shape[1] != 25:
        raise ValueError('Expected 25 value-weighted portfolios')
    excess = portfolios.sub(factors.RF, axis=0)
    x = excess.to_numpy()
    centered = x - x.mean(axis=0)
    covariance = np.einsum('ti,tj->ij', centered, centered) / len(x)
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    order = np.argsort(eigenvalues)[::-1]
    eigenvalues, eigenvectors = eigenvalues[order], eigenvectors[:, order]
    if eigenvalues.min() < -1e-12 or eigenvalues[2] <= 0:
        raise ValueError('Invalid PCA eigenvalues')
    v = eigenvectors[:, :3].copy()
    raw = np.einsum('ti,ik->tk', x, v)
    market_centered = factors['Mkt-RF'].to_numpy() - factors['Mkt-RF'].mean()
    for k in range(3):
        market_covariance = float(np.mean((raw[:, k] - raw[:, k].mean()) * market_centered))
        flip = market_covariance < 0
        if market_covariance == 0:
            flip = v[np.argmax(np.abs(v[:, k])), k] < 0
        if flip:
            v[:, k] *= -1
            raw[:, k] *= -1
    market_vol = factors['Mkt-RF'].std(ddof=0)
    multipliers = market_vol / raw.std(axis=0, ddof=0)
    weights = v * multipliers
    pcs = pd.DataFrame(np.einsum('ti,ik->tk', x, weights), index=months, columns=PCS)
    pc_cov = np.cov(pcs.to_numpy(), rowvar=False, ddof=0)
    pc_market_covariances = ((pcs - pcs.mean()).mul(market_centered, axis=0)).mean()
    if (pc_market_covariances < 0).any():
        raise AssertionError('Sign convention failed: negative covariance with Mkt-RF')
    np.testing.assert_allclose(pcs.std(ddof=0), market_vol, rtol=1e-11, atol=1e-13)
    np.testing.assert_allclose(pc_cov, np.eye(3) * market_vol**2, rtol=1e-10, atol=1e-13)
    np.testing.assert_allclose(np.einsum('ij,jk->ik', covariance, v), v * eigenvalues[:3], rtol=1e-10, atol=1e-13)
    np.testing.assert_allclose(pcs.to_numpy(), np.einsum('ti,ik->tk', x, weights), rtol=1e-12, atol=1e-13)
    pcs.to_csv(out / 'normalized_pc_returns.csv', float_format='%.15g')
    factors.to_csv(out / 'aligned_factors.csv', float_format='%.15g')
    excess.to_csv(out / 'portfolio_excess_returns.csv', float_format='%.15g')
    pd.DataFrame(weights, index=excess.columns, columns=PCS).rename_axis('Portfolio').to_csv(out / 'pc_portfolio_weights.csv', float_format='%.15g')
    pd.DataFrame(v, index=excess.columns, columns=PCS).rename_axis('Portfolio').to_csv(out / 'pc_eigenvectors.csv', float_format='%.15g')
    eigen_table = pd.DataFrame(dict(component=np.arange(1, 26), eigenvalue=eigenvalues,
                                    explained_variance_ratio=eigenvalues / eigenvalues.sum()))
    eigen_table['cumulative_explained_variance_ratio'] = eigen_table.explained_variance_ratio.cumsum()
    eigen_table.to_csv(out / 'eigenvalues_evr.csv', index=False, float_format='%.15g')
    all_rows, bandwidths = [], []
    for model, columns in [('Market', ['Mkt-RF']), ('FF3', ['Mkt-RF', 'HML', 'SMB'])]:
        for pc in PCS:
            rows, detail = regress(pcs[pc], factors[columns])
            all_rows.extend([dict(model=model, pc=pc, **row) for row in rows])
            bandwidths.append(dict(model=model, pc=pc, hac_lag=rows[0]['hac_lag'], **detail))
    results = pd.DataFrame(all_rows)
    results.to_csv(out / 'regression_results_full_precision.csv', index=False, float_format='%.15g')
    table = make_table(results)
    table.to_csv(out / 'regression_table.csv', index=False)
    tex = ['% Generated by scripts/q1e_pca_regressions.py; requires no extra LaTeX packages.',
           r'\begin{table}[htbp]', r'\centering',
           r'\caption{Q1(e): normalized PC regressions; alpha in percent per month}',
           r'\begin{tabular}{lrrr}', r'\hline', r'Statistic & PC1 & PC2 & PC3 \\', r'\hline']
    for row in table.itertuples(index=False, name=None):
        label = row[0].replace('%', r'\%')
        if label.startswith(('A:', 'B:')):
            tex.extend([r'\hline', r'\multicolumn{4}{l}{' + label + r'} \\'])
        else:
            tex.append(' & '.join([label] + list(row[1:])) + r' \\')
    tex.extend([r'\hline', r'\end{tabular}',
                r'\par\smallskip {\footnotesize Newey--West t-statistics appear in parentheses.}',
                r'\end{table}'])
    (out / 'regression_table.tex').write_text('\n'.join(tex) + '\n')
    comparisons = []
    for pc in PCS:
        a = results[(results.pc == pc) & (results.term == 'alpha')].set_index('model')
        comparisons.append(dict(pc=pc, market_adj_r2=a.loc['Market', 'adj_r_squared'],
                                ff3_adj_r2=a.loc['FF3', 'adj_r_squared'],
                                change_adj_r2=a.loc['FF3', 'adj_r_squared'] - a.loc['Market', 'adj_r_squared'],
                                market_alpha_percent=100*a.loc['Market', 'coefficient'],
                                ff3_alpha_percent=100*a.loc['FF3', 'coefficient'],
                                change_absolute_alpha_percent=100*(abs(a.loc['FF3', 'coefficient'])-abs(a.loc['Market', 'coefficient'])),
                                market_alpha_t=a.loc['Market', 't_nw'], ff3_alpha_t=a.loc['FF3', 't_nw']))
    pd.DataFrame(comparisons).to_csv(out / 'model_comparison.csv', index=False, float_format='%.15g')
    audit = dict(sample_start=str(months[0]), sample_end=str(months[-1]), observations=len(months),
                 input_observations={'portfolios': len(portfolios), 'factors': len(factors)},
                 inputs_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                 input_units='percent per month', internal_and_pc_csv_units='decimal per month',
                 alpha_table_units='percent per month', ddof=0,
                 eigenvector_sign='positive sample covariance with Mkt-RF; exactly zero covariance uses largest absolute loading positive (first input column breaks loading ties)',
                 weights_normalization='volatility only; weights are not forced to sum to one',
                 market_volatility=float(market_vol), pc_volatilities=pcs.std(ddof=0).to_dict(),
                 normalized_pc_covariance=pc_cov.tolist(),
                 pc_market_covariances=pc_market_covariances.to_dict(),
                 cumulative_evr_first_three=float(eigen_table.cumulative_explained_variance_ratio.iloc[2]),
                 hac_bandwidths=bandwidths,
                 versions=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__,
                               scipy=scipy.__version__, statsmodels=statsmodels.__version__))
    (out / 'audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    summary = [f"Sample: {months[0]} through {months[-1]}, T={len(months)}.",
               f"Common PC/market volatility: {100*market_vol:.8f}% per month.",
               "PCs have positive sample covariance with Mkt-RF; exactly zero covariance uses largest-absolute-loading-positive tie break.",
               f"First-three cumulative explained variance: {100*audit['cumulative_evr_first_three']:.8f}%.",
               "", "Numerical comparisons (alpha in percent per month):"]
    for row in comparisons:
        summary.append(
            f"{row['pc']}: adjusted R2 Market={row['market_adj_r2']:.8f}, "
            f"FF3={row['ff3_adj_r2']:.8f}; "
            f"alpha Market={row['market_alpha_percent']:.8f} "
            f"(NW t={row['market_alpha_t']:.8f}), "
            f"FF3={row['ff3_alpha_percent']:.8f} "
            f"(NW t={row['ff3_alpha_t']:.8f}); "
            f"change in absolute alpha={row['change_absolute_alpha_percent']:.8f}.")
    summary += ["", "See the regression table for actual factor exposures and selected lags.",
                "Economic interpretation is for the student to write; no PC/factor identity is assumed."]
    (out / 'numerical_summary.txt').write_text('\n'.join(summary) + '\n')
    print(f'Sample {months[0]} to {months[-1]}: {len(months)} observations')
    print(table.to_string(index=False))
    print(f'First-three cumulative EVR: {audit["cumulative_evr_first_three"]:.8f}')
    print(f'Outputs: {out}')


if __name__ == '__main__':
    main()
