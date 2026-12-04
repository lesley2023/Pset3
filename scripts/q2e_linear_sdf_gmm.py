"""Implement prompt/Q2e_prompt. Run: python3 scripts/q2e_linear_sdf_gmm.py.

Returns are used in their supplied units; no extra RF subtraction or rescaling.
GMM estimates (a,b) jointly with mean(M)=1 and denominator-T NW94 HAC.
"""
import argparse
import hashlib
import json
import platform
from pathlib import Path

import numpy as np
import pandas as pd
from nw94_hac import nw94_hac

ROOT = Path(__file__).resolve().parents[1]
FACTORS = ['rM', 'rE', 'rV']
PARAMETERS = ['a', 'bm', 'bE', 'bV']
MOMENTS = ['rM_M', 'rE_M', 'rV_M', 'M_minus_1']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'results/q2e')
    args = parser.parse_args()
    path = ROOT / 'data/ICAPMFactors Dataset.csv'
    raw = pd.read_csv(path)
    required = ['YEAR', 'MONTH'] + FACTORS
    if not set(required).issubset(raw):
        raise ValueError(f'Missing required columns: {required}')
    values = raw[FACTORS].apply(pd.to_numeric, errors='coerce')
    valid = np.isfinite(values.to_numpy()).all(axis=1)
    selected = raw.loc[valid, ['YEAR', 'MONTH']].copy()
    dates = pd.to_datetime(dict(year=selected.YEAR, month=selected.MONTH, day=1), errors='raise')
    frame = values.loc[valid].copy()
    frame.index = pd.PeriodIndex(dates, freq='M')
    frame.index.name = 'Month'
    frame = frame.sort_index()
    if not frame.index.is_unique:
        raise ValueError('Duplicate months: specify treatment before estimation')
    if len(frame) <= 3 or not np.all(np.diff(frame.index.asi8) == 1):
        raise ValueError('Need complete consecutive retained months for HAC; specify gap handling if not')
    f = frame.to_numpy()
    n = len(f)
    mu = f.mean(axis=0)
    q = np.einsum('ti,tj->ij', f, f) / n  # uncentered second moment, NOT covariance
    rank = int(np.linalg.matrix_rank(q))
    condition = float(np.linalg.cond(q))
    if rank != 3 or not np.isfinite(condition) or condition >= 1 / np.finfo(float).eps:
        raise ValueError('Q is singular or numerically noninvertible; no pseudoinverse fallback')
    centered_f = f - mu
    factor_covariance = np.einsum('ti,tj->ij', centered_f, centered_f) / n
    if np.linalg.matrix_rank(factor_covariance) != 3:
        raise ValueError('Factor covariance is singular')
    b = np.linalg.solve(factor_covariance, mu)
    a = float(1 + b @ mu)
    sdf = a - np.einsum('ti,i->t', f, b)
    moments = np.column_stack((f * sdf[:, None], sdf - 1))
    np.testing.assert_allclose(moments.mean(axis=0), 0, atol=1e-12, rtol=0)
    np.testing.assert_allclose(sdf.mean(), 1, atol=1e-12, rtol=0)
    d = np.block([[mu[:, None], -q], [np.ones((1, 1)), -mu[None, :]]])
    if np.linalg.matrix_rank(d) != 4:
        raise ValueError('Joint Jacobian is singular')
    s, lag, bandwidth = nw94_hac(moments, denominator='T')
    # Joint sandwich D^{-1} S D^{-T}, including intercept estimation.
    left = np.linalg.solve(d, s)
    covariance = np.linalg.solve(d, left.T).T / n
    covariance = (covariance + covariance.T) / 2
    if not np.isfinite(covariance).all() or np.linalg.eigvalsh(covariance).min() <= 0:
        raise ValueError('Coefficient covariance must be positive definite')
    joint_se = np.sqrt(np.diag(covariance))
    se = joint_se[1:]
    sigma = f.std(axis=0, ddof=0)
    result = pd.DataFrame(dict(factor=FACTORS, b=b, factor_volatility=sigma,
                               b_times_sigma=b*sigma, se_nw=se, t_nw=b/se))
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    result.to_csv(out / 'gmm_results_full_precision.csv', index=False, float_format='%.17g')
    result.to_csv(out / 'gmm_results_display.csv', index=False, float_format='%.4f')
    pd.DataFrame({'parameter': PARAMETERS, 'estimate': np.r_[a, b], 'se_nw': joint_se}).to_csv(
        out / 'joint_parameters_full_precision.csv', index=False, float_format='%.17g')
    frame.to_csv(out / 'estimation_factors.csv', float_format='%.17g')
    series = pd.DataFrame({'SDF': sdf}, index=frame.index)
    for k, label in enumerate(FACTORS):
        series[f'g_{label}'] = moments[:, k]
    series['g_M_minus_1'] = moments[:, 3]
    series.to_csv(out / 'sdf_and_moments.csv', float_format='%.17g')
    for name, array, rows, cols in [
            ('second_moment_Q', q, FACTORS, FACTORS),
            ('factor_covariance_Sigma', factor_covariance, FACTORS, FACTORS),
            ('jacobian_D', d, MOMENTS, PARAMETERS),
            ('moment_hac_S', s, MOMENTS, MOMENTS),
            ('coefficient_covariance', covariance, PARAMETERS, PARAMETERS)]:
        pd.DataFrame(array, index=rows, columns=cols).to_csv(out / f'{name}.csv', float_format='%.17g')
    audit = dict(sample_start=str(frame.index[0]), sample_end=str(frame.index[-1]),
                 observations=n, input_rows=len(raw), excluded_invalid_factor_rows=int((~valid).sum()),
                 normalization='E[M]=1', estimated_a=a, se_a=float(joint_se[0]),
                 sample_mean_sdf=float(sdf.mean()), parameter_order=PARAMETERS, moment_order=MOMENTS, factor_units='inferred decimals as supplied; no percent conversion or RF subtraction',
                 units_documentation='No separate local documentation found; see methodology caveat',
                 sample_mean_factors=dict(zip(FACTORS, mu.tolist())),
                 sample_mean_moments=dict(zip(MOMENTS, moments.mean(axis=0).tolist())),
                 max_absolute_mean_moment=float(np.max(np.abs(moments.mean(axis=0)))),
                 q_rank=rank, q_condition_number=condition, ddof=0, selected_hac_lag=lag,
                 bandwidth=bandwidth, input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                 versions=dict(python=platform.python_version(),numpy=np.__version__,pandas=pd.__version__))
    (out / 'audit.json').write_text(json.dumps(audit, indent=2)+'\n')
    tex = [r'\begin{table}[htbp]',r'\centering',
           r'\caption{Q2(e): just-identified SDF GMM, $E[M]=1$}',
           r'\begin{tabular}{lrrrrr}',r'\hline',
           r'Factor & $\hat b_k$ & $\hat\sigma_k$ & $\hat b_k\hat\sigma_k$ & NW SE & NW $t$ \\',r'\hline']
    for row in result.itertuples(index=False, name=None):
        tex.append(' & '.join([row[0]] + [f'{x:.4f}' for x in row[1:]])+r' \\')
    tex += [r'\hline',r'\end{tabular}',
            rf'\par\smallskip {{\footnotesize {frame.index[0]}--{frame.index[-1]}; $T={n}$; common HAC lag $L={lag}$.}}',
            rf'\par {{\footnotesize $\hat a={a:.4f}$; NW SE $={joint_se[0]:.4f}$; sample mean SDF $={sdf.mean():.4f}$.}}',
            r'\end{table}']
    (out/'gmm_table.tex').write_text('\n'.join(tex)+'\n')
    lines = [f'Sample: {frame.index[0]} through {frame.index[-1]}; T={n}.',
             f'Excluded invalid-factor rows: {int((~valid).sum())}.',
             f'Common NW94 lag: {lag}.',
             f'Maximum absolute sample mean moment: {audit["max_absolute_mean_moment"]:.3e}.',
             f'Intercept a={a:.4f}; joint NW SE={joint_se[0]:.4f}.',
             f'Sample mean SDF={sdf.mean():.4f}.',
             f'Sample mean moments: {dict(zip(MOMENTS, moments.mean(axis=0).tolist()))}',
             '',result.to_string(index=False, float_format=lambda x:f'{x:.4f}'),'',
             'The excess-return restrictions are homogeneous in (a,b): multiplying both',
             'by a common nonzero constant preserves them. E[M]=1 fixes that scale.',
             'The intercept is estimated jointly; this does not impose M>0.',
             '', 'Holding other factors fixed, a one-sample-standard-deviation increase',
             'in factor k changes the fitted SDF by -b_k*sigma_k:']
    for k,label in enumerate(FACTORS):
        lines.append(f'{label}: SDF change = {-b[k]*sigma[k]:.4f}.')
    lines += ['', 'These statements describe the specified linear SDF mechanically.',
              'Further economic interpretation is for the student to write.']
    (out/'numerical_summary.txt').write_text('\n'.join(lines)+'\n')
    (out/'methodology.txt').write_text(Path(__file__).with_name('Q2e_README.txt').read_text())
    print('\n'.join(lines))
    print(f'Outputs: {out}')


if __name__ == '__main__':
    main()
