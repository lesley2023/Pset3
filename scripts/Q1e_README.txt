Q1(e): covariance PCA and factor regressions

From the Pset3 directory:
    python3 -m pip install -r scripts/requirements_q1e.txt
    python3 scripts/q1e_pca_regressions.py

The script resolves input paths relative to itself, so it also works from a
separate current directory. Optional: --output-dir /path/to/new/output/folder
Default output folder: results/q1e/. Existing input and solution files are not
modified. Re-running replaces only this script's named output files.

The current supplied inputs must both cover every month from 1926-07 through
2026-09 (1,203 months). If inputs change, the script stops rather than silently
altering the specified sample or missing-data design.

Outputs:
  regression_table.csv / .tex: requested two-panel, four-decimal table;
      alpha in percent per month, unit-free betas, HAC t-statistics underneath.
  regression_results_full_precision.csv: coefficients/SE in decimal-return units,
      t-statistics, adjusted R-squared, observations, and selected lag.
  normalized_pc_returns.csv: PCs in decimal monthly return units.
  pc_portfolio_weights.csv: FINAL holdings after sign and volatility scaling;
      applying them to the 25 excess returns reconstructs the normalized PCs.
      These weights are not normalized to sum to one.
  pc_eigenvectors.csv: unscaled/sign-oriented unit eigenvectors.
  eigenvalues_evr.csv: all 25 eigenvalues (decimal-return squared units), EVRs,
      and cumulative EVRs; use rows 1-3 for the requested components.
  aligned_factors.csv / portfolio_excess_returns.csv: analysis-ready audit panels.
  model_comparison.csv: numerical comparison for your economic interpretation.
  numerical_summary.txt: automatically generated numerical facts only.
  audit.json: sample, input SHA256 hashes, exact runtime versions, volatility and
      covariance checks, bandwidth pilot details and score projection weights.
  methodology.txt: HAC formulas and inherited Pset2 conventions.

Validation inside the script checks PCA eigen-equations, PC reconstruction,
volatility matching, PC orthogonality, zero OLS score means, valid HAC matrices,
and the conventional T-denominator score sandwich against statsmodels cov_hac.
The reported T-lag-denominator HAC is separately inherited from Pset2; it is NOT
claimed to be identical to statsmodels' default or sandwich::NeweyWest defaults.

Economic discussion is not generated. The current prompt requests code and
outputs; model_comparison.csv and numerical_summary.txt supply numerical facts
for your own later interpretation. No economic answer was inserted into the
solution. No assumption is made that a particular PC is SMB or HML.

PC signs follow prompt/Q1e_prompt.md: positive sample covariance with Mkt-RF;
exactly zero covariance uses the largest-absolute-loading-positive tie break.
