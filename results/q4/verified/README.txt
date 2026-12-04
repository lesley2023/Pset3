Pset3 Q4(a-c): Campbell-Cochrane monthly dividend-claim implementation

REPRODUCTION
From Pset3:
    python3 -m pip install -r scripts/requirements_q4.txt
    python3 scripts/q4_habit_model.py
Or run the script by its full path from any directory. Optional:
    python3 scripts/q4_habit_model.py --output-dir /path/to/new/results
Requires numpy, scipy, matplotlib; no external dataset or internet is needed.
The default destination is results/q4. If the destination already contains files,
a distinct run_<UTC timestamp> subdirectory is created; nothing is overwritten.
All four accuracy checks are included in the default run.

SOURCES AND SCOPE
Implements the student's prompt/Q4_prompt and assignment Equations (4.1)-(4.13).
Consulted course Module5_Notes/part4.tex, slide 4.7, for function iteration.
The numerical core is adapted from existing workspace Others/Question4/solve_q4.py;
that code and its outputs, and the student's written solution, are preserved.
No economic argument or replacement written solution is generated.

CALIBRATION
Monthly g=0.0189/12, sigma_c=0.015/sqrt(12), sigma_d=0.112/sqrt(12),
rho=0.2, phi=0.87**(1/12), delta=0.89**(1/12), gamma=2, Sbar=0.057.
sbar=log(Sbar), smax=sbar+(1-Sbar^2)/2. For s<=smax,
lambda(s)=sqrt(1-2*(s-sbar))/Sbar-1; otherwise lambda=0.
The state is never clipped at smax or at a numerical grid endpoint.
The tiny nonnegative radicand guard in lambda handles evaluation of its inactive
branch only; it does not truncate active states or alter the transition rule.

FUNCTION ITERATION AND EXPECTATIONS
Start PD=1. At each step apply PD_new=E[f*(1+PD_old(s_next))].
Convergence requires max(abs(PD_new-PD_old)/(1+abs(PD_new)))<1e-11,
with maximum 30,000 iterations. Nonfinite/nonpositive prices cause an error.
The saved grid residual and function-update criterion measure iteration convergence;
independent off-grid, quadrature and domain checks measure approximation accuracy.

Let A=-gamma*(1+lambda), sigma_cd=rho*sigma_c*sigma_d. Joint normality implies
  E[exp(A*c+d)*H(c)]
  = exp((A^2*sigma_c^2+sigma_d^2+2*A*sigma_cd)/2)*E[H(c_star)]
where c_star is normal with mean A*sigma_c^2+sigma_cd and variance sigma_c^2.
This Gaussian change of measure analytically integrates the dividend shock while
preserving correlation, leaving one normal integral evaluated by Gauss-Hermite
quadrature (scipy.special.roots_hermitenorm). Weights sum to one. Baseline order
160. A separate direct 2D correlated-normal integration checks this reduction.
Expected log returns use Eq. (4.6) with physical, untilted consumption shocks:
E[d_innovation]=0 even with correlation, so only log(1+PD(s_next)) needs quadrature.
Return functions use order 320. The equation is evaluated directly in levels;
there is no log-linearization of the pricing equation.

GRID AND BOUNDARY RULE
Baseline requested grid size 8,001, lower endpoint -1280, upper smax+0.25.
Nodes: upper-(upper-lower)*u^3, u evenly spaced from 1 to 0; sbar and smax are
inserted exactly. Actual node count is reported. This concentrates nodes near
visited states while retaining a long left tail under the pricing distribution.
The pricing-tilted consumption mean can drive integration states much lower
than any physically simulated state; a grid covering simulations alone can be
misleading. The far-left endpoint concerns pricing integration, not a plausible
realized surplus ratio. exp(s) can underflow to zero in the far-left grid CSV;
the solver and interpolation operate in log-state s, not on exp(s).
Use piecewise linear PD interpolation in s and constant endpoint extrapolation.
This preserves positivity, but extrapolation is an approximation, not a model
restriction. Wider-domain and off-grid checks expose its effect. Neither smax
nor a grid endpoint is a reflecting/absorbing boundary for physical states.

ACCURACY CHECKS
All alternatives use the SAME 500,000 shocks, state path and dividend growth:
- Refine requested nodes 8,001 -> 12,001, holding domain and pricing order fixed.
- Refine pricing quadrature 160 -> 320, holding grid/domain fixed.
- Expand lower endpoint -1280 -> -2560 and upper smax+0.25 -> smax+0.50,
  with 16,001 nodes and order 240 so the larger domain is adequately resolved.
- Combined expanded domain, 16,001 nodes, order 320.
Save alternative grids, function differences over the simulated state range,
annual statistics and differences. Also report PD sensitivity across the FULL
baseline domain and locate its maximum: expanded-domain boundary values can
change appreciably even when simulated-range prices and statistics are stable. Independent points include midpoints across
the full numerical domain and fresh points across/beyond the simulated range.
Evaluate their pricing residual using order 320; save all residuals.
Do not interpret a tiny on-grid iterative residual as exact global accuracy.
The largest far-tail residual can differ from the economically visited-range
residual. Neither finite-grid checks nor finite quadrature establish accuracy
at arbitrarily extreme Gaussian states. In the development run, extending the
left domain changed PD at s=-1280 by about 8.5%, despite simulated-range changes
below 0.005%. Report this boundary limitation rather than claiming uniform global
convergence. Pricing residuals alone cannot detect this truncation error. There is no tuning to published moments.

SIMULATION AND UNITS
Seed 820004, numpy default_rng; 500,000 months; s_0=sbar; no burn-in discarded.
Generate two independent standard normals; c=sigma_c*z1 and
 d=sigma_d*(rho*z1+sqrt(1-rho^2)*z2). This implements Eq. (4.5).
Compute state transitions, log PD, log dividend growth, log equity return and rf
from Eqs. (4.9)-(4.13), with the SAME interpolation/extrapolation as the solver.
Check innovation sample SDs/correlation, simulated state range and grid coverage;
report states above smax separately. Runtime checks require relative innovation
SD deviations below 1%, correlation error below 0.01, simulated-range scaled
off-grid residuals below 5e-4, and changes in annual mean/SD below 0.02 percentage
points. Actual deviations are saved; these tolerances are numerical checks, not
statistical acceptance tests of the model.
Use the prescribed rf=-log(delta)+gamma*g-gamma*(1-phi)/2 throughout.
A full year is 12 consecutive months starting at month 1. Use 41,666 complete
nonoverlapping years; final 8 months remain in the monthly archive and are omitted
only from annual statistics. Annual excess = sum(monthly log equity returns)-12*rf.
Annual SD uses ddof=1. Report mean and SD in percent/year; mean/SD is unitless.
PD is price divided by MONTHLY dividends. Figures plot PD itself, not PD/12;
functions.csv also supplies PD/12, its annual-dividend equivalent (12 times the
current monthly dividend, not an observed trailing annual dividend).
Return plots multiply monthly expected log returns and rf by 12*100; no simple
return conversion or sqrt(12) approximation is substituted.
The displayed S range starts at 0.002 and extends past the sensitivity cutoff;
the solver domain is much wider and is saved in full.

CALIBRATION LIMITATION
Keep assignment parameters and its explicit constant rf formula unchanged.
The rounded Sbar=0.057 differs slightly from sigma_c*sqrt(gamma/(1-phi)).
Consequently the rate implied directly by the calibrated SDF is not exactly the
assignment's constant rate, even below the cutoff. Above smax, lambda=0 also
breaks exact rate constancy. summary.json reports these discrepancies separately.
Do not claim an exact replication of the paper's Table 2 or use simple-return
paper statistics as numerical targets for the requested log-return moments.

OUTPUTS (all numerical CSVs use 17 significant digits)
- summary.json: calibration, function-iteration diagnostics, shock/state checks,
  numerical sensitivity, independent integration checks, versions and input hashes.
- pd_grid.csv and pd_grid_<configuration>.csv: s, exp(s), monthly-dividend PD.
- functions.csv: price function, PD/12, monthly expected log equity return/rf,
  and annualized returns in percent (fine plotting grid).
- simulated_monthly_series.npz: every simulated month, previous/current s,
  S, initial s, both innovations, log dividend growth, log PD, log equity/risk-free/
  excess returns. Load with numpy.load; arrays align to months 1..500000.
- annual_returns.csv: 41,666 complete-year equity/risk-free/excess log returns.
- summary_statistics.csv and summary_table.tex: requested statistics, baseline
  and numerical alternatives (same shocks). CSV has full precision; LaTeX four decimals.
- offgrid_pricing_residuals.csv: interpolation, fresh RHS, scaled residual.
- pd_function.pdf/.png and expected_returns.pdf/.png: requested figures.
- numerical_summary.txt: concise numerical findings; this README.txt.

No inference about model success is generated; interpret the numerical results yourself.
