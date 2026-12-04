Q2(e): mean-one unconditional three-factor linear SDF, joint just-identified GMM

Run from Pset3: python3 scripts/q2e_linear_sdf_gmm.py
Dependencies: numpy, pandas. Optional: --output-dir /path/to/output
Paths resolve relative to the script. Named results/q2e outputs are replaced.

Specification: prompt/Q2e_prompt. Input: data/ICAPMFactors Dataset.csv.
YEAR/MONTH and finite rM/rE/rV observations; sorted unique consecutive months.
No logarithms or additional RF subtraction. Returns retained as supplied in
inferred decimal units. No separate dataset documentation was found locally;
the CSV has only column headers. Magnitudes and comparison of rM to the local
French monthly Mkt-RF series support decimal units, but do not independently
establish the construction or units of rE/rV. No unsupported conversion applied.

mu=mean(f), Q=mean(ff'), Sigma=mean((f-mu)(f-mu)'), divisor T.
b=solve(Sigma,mu); a=1+b'mu; M=a-f'b. Check nonsingular Sigma and
D=[mu,-Q;1,-mu']. Parameter order: a,bm,bE,bV. Moment order:
rM*M,rE*M,rV*M,M-1. Verify all four moment means zero and mean(M)=1.
Normalization E[M]=1 determines the otherwise arbitrary scale; no M>0 imposed.

Joint covariance: V=solve(D,S) solve(D,...) transpose / T, i.e.
D^{-1} S D^{-T}/T. Both sides use linear solves. Factor SEs use the joint
covariance, accounting for intercept estimation and the normalization.
Volatility ddof=0; standardized loading b*sigma; factor t=b/SE.
A one-sigma factor increase changes M by -b*sigma, holding other factors fixed.

HAC: centered four-dimensional moments, equal-weight scalar projection h=sum(g).
Reuse verified Pset2 NW94 Bartlett formula and CEILING rounding conventions,
with revised prompt's denominator T for BOTH pilot and final autocovariances:
  m=min(ceil(4*(T/100)^(2/9)),T-1)
  c_l=sum(h_t*h_{t-l})/T
  s0=c0+2*sum(c_l,l=1..m); s1=2*sum(l*c_l,l=1..m)
  bandwidth=1.1447*((s1/s0)^2*T)^(1/3)
  L=min(ceil(bandwidth),T-1)
  Gamma_l=sum(centered_g_t*centered_g_{t-l}')/T
  S=Gamma_0+sum((1-l/(L+1))*(Gamma_l+Gamma_l'),l=1..L).
No prewhitening or finite-sample adjustment. This is data-driven selection,
not a fixed/sample-size-only lag. Formula cross-checked against authoritative
sandwich source: https://github.com/cran/sandwich/blob/master/R/vcovHAC.R
That package uses FLOOR rounding; we preserve the existing verified project
CEILING convention explicitly rather than claiming identical package output.
The optional denominator='T' in nw94_hac leaves its default T-lag behavior
unchanged for existing callers. No Q1(e) method or outputs changed.

Outputs: factor full-precision/display CSVs; joint_parameters_full_precision.csv
(including intercept estimate/SE); LaTeX table; estimation factors; fitted monthly
SDF and four moments; Q, Sigma, joint D, four-dimensional S and V matrices;
audit.json with dates/T, normalization, a/SE, mean SDF, four mean moments,
selected lag/formula diagnostics, input hash and versions; numerical summary;
this methodology. No changes to the student's written solution.
