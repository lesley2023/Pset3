Q2(e): unconditional three-factor linear SDF, just-identified GMM

From Pset3:
    python3 -m pip install numpy pandas
    python3 scripts/q2e_linear_sdf_gmm.py
Optional: --output-dir /path/to/output
Input paths resolve relative to the script, independent of working directory.
Re-running replaces this script's named results/q2e outputs only.

Source: prompt/Q2e_prompt. Input YEAR/MONTH date columns; factors rM, rE, rV.
Use the original return units as supplied. No RF subtraction, percent conversion,
volatility rescaling, winsorization or SDF positivity constraint. Keep all rows
with finite numeric values for all three factors, as specified; report exclusions.
Sort months. Stop on duplicate dates or retained calendar gaps rather than
choosing a new aggregation or HAC missing-date convention.

Normalize a=1; this is an intercept normalization, not E[M]=1. Homogeneous
excess-return restrictions identify scale only after normalization. Estimate
Q=mean(f*f'), mu=mean(f), b=solve(Q,mu), M=1-f'b. Q is UNCENTERED.
Jacobian D=-Q; covariance solve(Q,S) followed by a second solve implements
Q^{-1} S Q^{-1}/T. Report b, volatility (ddof=0), b*volatility, NW SE and b/SE.
A one-volatility increase changes M by -b*volatility, holding other factors fixed.
No broader economic interpretation is generated or added to the solution.

Reused HAC: scripts/nw94_hac.py is a numpy-only port of the routine already
verified in Q1(e) against Pset2 q3b_gmm_risk_aversion.newey_west_1994 and
q3c_gmm_managed_returns.moment_hac. Q1(e) source remains unchanged.
Centered g_t=f_t*M_t are the three input columns, not returns or residuals alone.
Use their equal-weight sum to select one common lag:
  m=min(ceil(4*(T/100)^(2/9)),T-1)
  c_l=sum u_t*u_{t-l}/(T-l), with centered u=sum(centered g columns)
  s0=c0+2*sum_{l=1}^m c_l; s1=2*sum_{l=1}^m l*c_l
  b_bandwidth=1.1447*((s1/s0)^2*T)^(1/3)
  L=min(ceil(b_bandwidth),T-1).
Bartlett weights 1-l/(L+1); vector autocovariance divisors T-l.
No prewhitening, no extra finite-sample correction; pilot/final CEILING rounding.
These are inherited Pset2 conventions, not arbitrary fixed lags. The T-l
convention need not produce a PSD matrix for every sample: the code validates
positive definiteness and stops rather than changing estimator or clipping.
Details, projection weights, dates, moments, input hash and versions are in audit.json.

Outputs: full-precision/display results CSVs; LaTeX table; estimation factors;
SDF/moment series; Q, D, HAC S and coefficient covariance matrices; audit.json;
numerical_summary.txt and this methodology.txt. No solution.tex edits.
