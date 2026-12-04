#!/usr/bin/env python3
"""Pset3 Q4(a-c), implementing prompt/Q4_prompt and assignment (4.1)-(4.13).

Run: python3 scripts/q4_habit_model.py
No data download needed. Existing outputs are preserved in separate run folders.
Numerical core adapted from workspace Others/Question4/solve_q4.py; no files there
are modified. See Q4_README.txt for methods, units, checks and limitations.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import time

# Keep matplotlib caches outside the user's home directory and repository.
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "pset3-q4-matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import scipy
from scipy.sparse import coo_matrix
from scipy.special import roots_hermitenorm

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Parameters:
    g: float = 0.0189 / 12
    sigma_c: float = 0.0150 / np.sqrt(12)
    sigma_d: float = 0.112 / np.sqrt(12)
    rho_cd: float = 0.2
    phi: float = 0.87 ** (1 / 12)
    delta: float = 0.89 ** (1 / 12)
    gamma: float = 2.0
    Sbar: float = 0.057

    @property
    def sbar(self):
        return np.log(self.Sbar)

    @property
    def smax(self):
        return self.sbar + 0.5 * (1 - self.Sbar**2)

    @property
    def covariance_cd(self):
        return self.rho_cd * self.sigma_c * self.sigma_d

    @property
    def rf(self):
        # Required by assignment equations (4.8) and (4.13).
        return -np.log(self.delta) + self.gamma * self.g - self.gamma / 2 * (1 - self.phi)


def sensitivity(s, p):
    s = np.asarray(s)
    return np.where(s <= p.smax,
                    np.sqrt(np.maximum(1 - 2 * (s - p.sbar), 0)) / p.Sbar - 1,
                    0.0)


def normal_rule(n):
    z, w = roots_hermitenorm(n)
    return z, w / np.sqrt(2 * np.pi)


def interpolation_operator(grid, points, weights):
    """Linear interpolation inside domain, constant continuation at boundaries.

    Boundary treatment is numerical only; the underlying Gaussian state process
    is never clipped. Domain sensitivity is checked separately.
    """
    n, q = points.shape
    x = np.clip(points, grid[0], grid[-1])
    j = np.searchsorted(grid, x, side="right") - 1
    j = np.clip(j, 0, len(grid) - 2)
    t = (x - grid[j]) / (grid[j + 1] - grid[j])
    r = np.broadcast_to(np.arange(n)[:, None], (n, q))
    return coo_matrix((np.r_[(weights * (1 - t)).ravel(), (weights * t).ravel()],
                       (np.r_[r.ravel(), r.ravel()], np.r_[j.ravel(), (j + 1).ravel()])),
                      shape=(n, len(grid))).tocsr()


def pricing_operator(grid, order, p):
    """Exact Gaussian change of measure reduces the double expectation to 1D.

    a=-gamma(1+lambda); E[exp(a*c+d) h(c)]
    = exp(Var(a*c+d)/2) E[h(c*)],
    where c* ~ N(a*sigma_c^2+sigma_cd, sigma_c^2).
    This accounts for dividend/consumption correlation without Monte Carlo noise.
    """
    z, w = normal_rule(order)
    lam = sensitivity(grid, p)
    a = -p.gamma * (1 + lam)
    log_b = (np.log(p.delta) + (1 - p.gamma) * p.g
             + p.gamma * (1 - p.phi) * (grid - p.sbar)
             + 0.5 * (a**2 * p.sigma_c**2 + p.sigma_d**2
                      + 2 * a * p.covariance_cd))
    b = np.exp(log_b)
    tilted_c = (a * p.sigma_c**2 + p.covariance_cd)[:, None] + p.sigma_c * z
    next_s = ((1 - p.phi) * p.sbar + p.phi * grid[:, None]
              + lam[:, None] * tilted_c)
    K = interpolation_operator(grid, next_s, b[:, None] * w)
    return K, b


def solve(p, ngrid=8001, order=160, lower=-1280.0, upper_offset=0.25,
          tol=1e-11, max_iterations=30000):
    upper = p.smax + upper_offset
    # Concentrate nodes near economically visited states while retaining a
    # long left tail, which matters under the pricing (tilted) distribution.
    u = np.linspace(1, 0, ngrid)
    grid = upper - (upper-lower)*u**3
    # Include the cutoff and steady state exactly without making either a boundary.
    grid = np.unique(np.r_[grid, p.smax, p.sbar])
    ngrid = len(grid)
    K, b = pricing_operator(grid, order, p)
    pd = np.ones(ngrid)
    for iteration in range(1, max_iterations + 1):
        updated = b + K @ pd  # PD^(k+1)=E[f]+E[f PD^(k)(s')].
        change = np.max(np.abs(updated - pd) / (1 + np.abs(updated)))
        pd = updated
        if not np.all(np.isfinite(pd)) or np.any(pd <= 0):
            raise RuntimeError("Nonfinite or nonpositive price/dividend ratio")
        if change < tol:
            break
    else:
        raise RuntimeError("Function iteration did not converge")
    residual = b + K @ pd - pd
    info = dict(ngrid=ngrid, order=order, lower=lower, upper=float(grid[-1]),
                iterations=iteration, relative_change=float(change),
                tolerance=tol, maximum_iterations=max_iterations, initial_guess=1.0,
                pd_min=float(pd.min()), pd_max=float(pd.max()),
                max_relative_residual=float(np.max(np.abs(residual) / (1 + pd))))
    return grid, pd, info


def expected_log_return(s, grid, pd, p, order=240):
    z, w = normal_rule(order)
    s = np.atleast_1d(s)
    next_s = ((1 - p.phi) * p.sbar + p.phi * s[:, None]
              + sensitivity(s, p)[:, None] * p.sigma_c * z)
    # Dividend innovation has zero unconditional mean. Correlation does not
    # change E[d+log(1+PD(s'))]=E[d]+E[log(1+PD(s'))].
    return p.g + np.sum(np.log1p(np.interp(next_s, grid, pd)) * w, axis=1) - np.log(np.interp(s, grid, pd))


def simulate(grid, pd, p, months=500000, seed=820004):
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((months, 2))
    c = p.sigma_c * z[:, 0]
    d = p.sigma_d * (p.rho_cd * z[:, 0] + np.sqrt(1 - p.rho_cd**2) * z[:, 1])
    s = np.empty(months + 1)
    s[0] = p.sbar
    for t in range(months):
        previous = s[t]
        lam = (np.sqrt(1 - 2 * (previous - p.sbar)) / p.Sbar - 1
               if previous <= p.smax else 0.0)
        s[t + 1] = (1 - p.phi) * p.sbar + p.phi * previous + lam * c[t]
    prices = np.interp(s, grid, pd)
    pd_log = np.log(prices[1:])
    dg = p.g + d
    re = dg + np.log1p(prices[1:]) - np.log(prices[:-1])
    # Exactly 500,000 months are simulated. Only complete nonoverlapping years
    # enter annual statistics; the final 8 months stay in the monthly archive.
    nyears = months // 12
    annual_re = re[:nyears * 12].reshape(nyears, 12).sum(axis=1)
    annual_excess = annual_re - 12 * p.rf
    mean, sd = float(annual_excess.mean()), float(annual_excess.std(ddof=1))
    info = dict(months=months, seed=seed, initial_s=float(s[0]), burn_in=0,
                complete_years=nyears, unused_months_for_annual_stats=months % 12,
                mean_annual_log_excess=mean, sd_annual_log_excess=sd,
                annual_log_sharpe=mean / sd, rf_annual_log=12 * p.rf,
                min_simulated_s=float(s.min()), max_simulated_s=float(s.max()),
                states_outside_grid=int(np.sum((s < grid[0]) | (s > grid[-1]))),
                states_above_smax=int(np.sum(s > p.smax)),
                min_simulated_S=float(np.exp(s.min())), max_simulated_S=float(np.exp(s.max())),
                empirical_sigma_c=float(c.std(ddof=1)),
                empirical_sigma_d=float(d.std(ddof=1)),
                empirical_rho_cd=float(np.corrcoef(c, d)[0, 1]))
    return (s, c, d, dg, pd_log, re, annual_re, annual_excess), info



def save_csv(path, header, values):
    np.savetxt(path, values, delimiter=",", header=header, comments="", fmt="%.17g")


def path_statistics(s, dg, grid, pd, p):
    prices = np.interp(s, grid, pd)
    if not np.all(np.isfinite(prices)) or np.any(prices <= 0):
        raise RuntimeError("Nonpositive or nonfinite simulated price/dividend ratio")
    re = dg + np.log1p(prices[1:]) - np.log(prices[:-1])
    annual = re[:len(re)//12*12].reshape(-1, 12).sum(axis=1)
    excess = annual - 12*p.rf
    return re, annual, excess, dict(
        mean_annual_log_excess=float(excess.mean()),
        sd_annual_log_excess=float(excess.std(ddof=1)),
        annual_log_mean_over_sd=float(excess.mean()/excess.std(ddof=1)))


def pricing_rhs(states, grid, pd, p, order=320):
    """Fresh states/quadrature, independent of the grid interpolation matrix."""
    z, w = normal_rule(order)
    states = np.asarray(states)
    lam = sensitivity(states, p)
    a = -p.gamma*(1+lam)
    b = np.exp(np.log(p.delta)+(1-p.gamma)*p.g
               +p.gamma*(1-p.phi)*(states-p.sbar)
               +0.5*(a*a*p.sigma_c**2+p.sigma_d**2+2*a*p.covariance_cd))
    ns = ((1-p.phi)*p.sbar+p.phi*states[:, None]
          +lam[:, None]*((a*p.sigma_c**2+p.covariance_cd)[:, None]+p.sigma_c*z))
    return b*np.sum((1+np.interp(ns, grid, pd))*w, axis=1)


def original_2d_rhs(state, grid, pd, p, order=160):
    """Direct original correlated double integral; check Gaussian tilting."""
    z, w = normal_rule(order)
    c = p.sigma_c*z[:, None]
    d = p.sigma_d*(p.rho_cd*z[:, None]+np.sqrt(1-p.rho_cd**2)*z[None, :])
    lam = sensitivity(state, p)
    ns = (1-p.phi)*p.sbar+p.phi*state+lam*c
    f = np.exp(np.log(p.delta)+(1-p.gamma)*p.g
               +p.gamma*(1-p.phi)*(state-p.sbar)-p.gamma*(1+lam)*c+d)
    return float(np.sum(f*(1+np.interp(ns, grid, pd))*w[:, None]*w[None, :]))


def make_figures(out, states, pd, ere, p):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": 0.2})
    S = np.exp(states)
    fig, ax = plt.subplots(figsize=(7, 4.2), constrained_layout=True)
    ax.plot(S, pd, color="#174f78", lw=2)
    ax.axvline(p.Sbar, color="0.4", ls="--", lw=1, label=r"$\bar S=0.057$")
    ax.axvline(np.exp(p.smax), color="#a64b29", ls=":", lw=1,
               label=r"$S_{\max}$: sensitivity cutoff")
    ax.set(xlabel=r"Surplus consumption ratio $S=\exp(s)$",
           ylabel=r"Price / monthly dividend, $PD(s)=P/D_{\rm monthly}$",
           xlim=(0, S[-1]))
    ax.legend(frameon=False, fontsize=9)
    for extension in ("pdf", "png"):
        fig.savefig(out/f"pd_function.{extension}", dpi=180)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4.2), constrained_layout=True)
    ax.plot(S, 1200*ere, color="#174f78", lw=2, label=r"$12E[r_{e,t+1}\mid s_t]$")
    ax.axhline(1200*p.rf, color="#a64b29", lw=1.6, label=r"$12r_f$ (assignment)")
    ax.axvline(p.Sbar, color="0.4", ls="--", lw=1)
    ax.axvline(np.exp(p.smax), color="0.5", ls=":", lw=1)
    ax.set(xlabel=r"Surplus consumption ratio $S=\exp(s)$",
           ylabel="Annualized log return (% per year)", xlim=(0, S[-1]))
    ax.legend(frameon=False, fontsize=9)
    for extension in ("pdf", "png"):
        fig.savefig(out/f"expected_returns.{extension}", dpi=180)
    plt.close(fig)


def choose_output(requested):
    # The prompt explicitly requires preserving previously generated files.
    out = requested
    if out.exists() and any(out.iterdir()):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        out = out/f"run_{stamp}"
    if not out.exists():
        out.mkdir(parents=True, exist_ok=False)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT/"results/q4")
    args = parser.parse_args()
    out = choose_output(args.output_dir)
    started = time.perf_counter()
    p = Parameters()
    grid, pd, solve_info = solve(p)
    print("Baseline function iteration:", solve_info, flush=True)
    sim, sim_info = simulate(grid, pd, p)
    s, c, d, dg, pdlog, re, ar, ax = sim
    _, _, _, base_stats = path_statistics(s, dg, grid, pd, p)
    # Archive every simulated month, retaining the initial state separately.
    np.savez_compressed(out/"simulated_monthly_series.npz", month=np.arange(1, len(re)+1),
                        s_initial=s[0], s_previous=s[:-1], s=s[1:], S=np.exp(s[1:]),
                        consumption_innovation=c, dividend_innovation=d,
                        dividend_log_growth=dg, log_PD=pdlog,
                        log_equity_return=re, monthly_log_rf=np.full(len(re), p.rf),
                        monthly_log_excess_return=re-p.rf)
    save_csv(out/"annual_returns.csv",
             "year,annual_log_equity_return,annual_log_rf,annual_log_excess_return",
             np.c_[np.arange(1, len(ar)+1), ar, np.full(len(ar),12*p.rf), ax])
    save_csv(out/"pd_grid.csv", "s,S,PD_monthly_dividend", np.c_[grid,np.exp(grid),pd])
    # Extend figures beyond the sensitivity cutoff; it is not a state boundary.
    plot_s = np.linspace(np.log(0.002), grid[-1], 700)
    plot_pd = np.interp(plot_s, grid, pd)
    plot_ere = expected_log_return(plot_s, grid, pd, p, order=320)
    make_figures(out, plot_s, plot_pd, plot_ere, p)
    save_csv(out/"functions.csv", "s,S,PD_monthly_dividend,PD_annual_dividend_equivalent,"
             "expected_monthly_log_equity_return,monthly_log_rf,"
             "annualized_expected_log_equity_return_percent,annualized_log_rf_percent",
             np.c_[plot_s,np.exp(plot_s),plot_pd,plot_pd/12,plot_ere,
                   np.full(len(plot_s),p.rf),1200*plot_ere,np.full(len(plot_s),1200*p.rf)])

    # Comparisons use identical shocks AND state path; only the price function changes.
    compare_s = np.linspace(s.min(), s.max(), 1201)
    ref_pd = np.interp(compare_s, grid, pd)
    ref_ere = expected_log_return(compare_s, grid, pd, p, order=320)
    checks = []
    configurations = [
        (12001,160,-1280.0,0.25,"grid_refined"),
        (8001,320,-1280.0,0.25,"quadrature_refined"),
        (16001,240,-2560.0,0.50,"domain_expanded"),
        (16001,320,-2560.0,0.50,"combined_refined")]
    for n, q, low, upper_offset, label in configurations:
        gg, pp, ii = solve(p, ngrid=n, order=q, lower=low, upper_offset=upper_offset)
        rr, annual, excess, stats = path_statistics(s, dg, gg, pp, p)
        full_domain_difference = np.interp(grid, gg, pp)/pd-1
        tail_index = int(np.argmax(np.abs(full_domain_difference)))
        pd_difference = np.interp(compare_s, gg, pp)/ref_pd-1
        ere_difference = expected_log_return(compare_s,gg,pp,p,order=320)-ref_ere
        ii.update(label=label, **stats,
                  max_relative_pd_difference_on_baseline_domain=float(np.max(np.abs(full_domain_difference))),
                  largest_baseline_domain_difference_at_s=float(grid[tail_index]),
                  max_relative_pd_difference_on_simulated_range=float(np.max(np.abs(pd_difference))),
                  max_annualized_expected_return_difference_percent=float(1200*np.max(np.abs(ere_difference))),
                  max_absolute_monthly_return_difference=float(np.max(np.abs(rr-re))),
                  mean_difference_percentage_points=100*(stats["mean_annual_log_excess"]-base_stats["mean_annual_log_excess"]),
                  sd_difference_percentage_points=100*(stats["sd_annual_log_excess"]-base_stats["sd_annual_log_excess"]))
        checks.append(ii)
        save_csv(out/f"pd_grid_{label}.csv", "s,S,PD_monthly_dividend",np.c_[gg,np.exp(gg),pp])
        print(label, ii, flush=True)

    # Fresh midpoint states include rare low S and states above s_max.
    interior_midpoints=(grid[:-1]+grid[1:])/2
    off_s=np.unique(np.r_[np.linspace(s.min()-0.5,grid[-1]-1e-6,1603),
                         interior_midpoints[::max(1,len(grid)//1000)]])
    off_pd=np.interp(off_s,grid,pd)
    rhs=pricing_rhs(off_s,grid,pd,p,order=320)
    off_error=(rhs-off_pd)/(1+off_pd)
    save_csv(out/"offgrid_pricing_residuals.csv", "s,PD_interpolated,pricing_rhs,scaled_residual",
             np.c_[off_s,off_pd,rhs,off_error])
    central_mask=(off_s>=s.min()) & (off_s<=s.max())
    original_checks=[]
    for state in [np.log(0.005),np.log(0.01),p.sbar,p.smax,s.max()]:
        original_rhs=original_2d_rhs(state,grid,pd,p)
        tilted_rhs=float(pricing_rhs(np.array([state]),grid,pd,p,order=320)[0])
        price=float(np.interp(state,grid,pd))
        original_checks.append(dict(s=float(state), original_2d_rhs=original_rhs,
                                   tilted_rhs=tilted_rhs, price=price,
                                   relative_price_residual=float(original_rhs/price-1),
                                   relative_tilting_difference=float(original_rhs/tilted_rhs-1)))
    lam=sensitivity(plot_s,p)
    implied_rf=(-np.log(p.delta)+p.gamma*p.g-p.gamma*(1-p.phi)*(plot_s-p.sbar)
                -0.5*p.gamma**2*(1+lam)**2*p.sigma_c**2)
    diagnostics=dict(
        max_offgrid_scaled_residual=float(np.max(np.abs(off_error))),
        max_offgrid_scaled_residual_on_simulated_range=float(np.max(np.abs(off_error[central_mask]))),
        independent_original_2d_checks=original_checks,
        Sbar_implied_by_exact_constant_rate=float(p.sigma_c*np.sqrt(p.gamma/(1-p.phi))),
        assignment_rf_annual_log_percent=float(1200*p.rf),
        sdf_implied_rf_at_sbar_annual_log_percent=float(1200*(-np.log(p.delta)+p.gamma*p.g
                                                    -0.5*p.gamma**2*p.sigma_c**2/p.Sbar**2)),
        max_rf_discrepancy_below_cutoff_percentage_points=float(1200*np.max(np.abs(
            implied_rf[plot_s<=p.smax]-p.rf))),
        max_rf_discrepancy_above_cutoff_percentage_points=float(1200*np.max(np.abs(
            implied_rf[plot_s>p.smax]-p.rf))),
        pd_at_sbar=float(np.interp(p.sbar,grid,pd)),
        expected_log_equity_return_at_sbar_annual_percent=float(1200*expected_log_return(p.sbar,grid,pd,p,320)[0]))
    # Diagnose rather than tune parameters/boundaries to the paper's numbers.
    assert solve_info["max_relative_residual"]<1e-9
    assert np.max(np.abs(off_error[central_mask]))<5e-4
    assert max(abs(row["relative_price_residual"]) for row in original_checks)<5e-4
    assert sim_info["states_outside_grid"]==0
    assert abs(sim_info["empirical_sigma_c"]/p.sigma_c-1)<0.01
    assert abs(sim_info["empirical_sigma_d"]/p.sigma_d-1)<0.01
    assert abs(sim_info["empirical_rho_cd"]-p.rho_cd)<0.01
    assert max(abs(row["mean_difference_percentage_points"]) for row in checks)<0.02
    assert max(abs(row["sd_difference_percentage_points"]) for row in checks)<0.02
    report=dict(parameters=asdict(p),derived_parameters=dict(sbar=float(p.sbar),smax=float(p.smax)),
                solver=solve_info,simulation=sim_info,numerical_checks=checks,diagnostics=diagnostics,
                conventions=dict(dividend_units="monthly; PD/12 is annual-dividend equivalent",
                                 annual_statistics="nonoverlapping complete years; log returns; ddof=1",
                                 extrapolation="constant endpoint values for PD; state never clipped",
                                 expectation="correlated Gaussian exact tilting + normal Gauss-Hermite quadrature"),
                versions=dict(python=platform.python_version(),numpy=np.__version__,
                              scipy=scipy.__version__,matplotlib=matplotlib.__version__),
                input_hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                              for name in ["prompt/Q4_prompt","Problem Set 3.pdf","scripts/q4_habit_model.py"]},
                elapsed_seconds=time.perf_counter()-started)
    (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
    all_rows=[dict(label="baseline",**base_stats),*checks]
    save_csv(out/"summary_statistics.csv", "mean_annual_log_excess_percent,sd_annual_log_excess_percent,mean_over_sd",
             np.array([[100*x["mean_annual_log_excess"],100*x["sd_annual_log_excess"],
                        x["annual_log_mean_over_sd"]] for x in all_rows]))
    # Keep labels beside the numerical CSV so configurations are unambiguous.
    numeric=(out/"summary_statistics.csv").read_text().splitlines()
    (out/"summary_statistics.csv").write_text("configuration,"+numeric[0]+"\n"+
        "\n".join(x["label"]+","+line for x,line in zip(all_rows,numeric[1:]))+"\n")
    tex=[r"\begin{table}[htbp]",r"\centering",r"\caption{Q4(c): simulated annual log excess returns}",
         r"\label{tab:q4-simulation}",r"\begin{tabular}{lrrr}",r"\hline",
         r"Numerical configuration & Mean (\%/year) & SD (\%/year) & Mean/SD \\",r"\hline"]
    for x in all_rows:
        label=x["label"].replace("_"," ")
        tex.append(f"{label} & {100*x['mean_annual_log_excess']:.4f} & "
                   f"{100*x['sd_annual_log_excess']:.4f} & {x['annual_log_mean_over_sd']:.4f}"+r" \\")
    tex += [r"\hline",r"\end{tabular}",
            r"\par\smallskip {\footnotesize 500,000 months; 41,666 complete years; sample SD uses $N-1$.}",
            r"\par {\footnotesize Identical shocks and states for every row. Final eight months retained only in monthly archive.}",
            r"\end{table}"]
    (out/"summary_table.tex").write_text("\n".join(tex)+"\n")
    (out/"README.txt").write_text(Path(__file__).with_name("Q4_README.txt").read_text())
    summary=["Q4(a-c) numerical run (no economic answer text generated).",
             f"Output directory: {out}",
             f"Function iteration: {solve_info['iterations']} iterations; scaled update {solve_info['relative_change']:.3e}.",
             f"Mean annual log excess return: {100*base_stats['mean_annual_log_excess']:.4f}%.",
             f"Annual log excess SD: {100*base_stats['sd_annual_log_excess']:.4f}%.",
             f"Mean/SD: {base_stats['annual_log_mean_over_sd']:.4f}.",
             f"Assignment annual log rf: {1200*p.rf:.4f}%.",
             f"State range: [{s.min():.6f}, {s.max():.6f}]; states outside grid: {sim_info['states_outside_grid']}.",
             f"Full-domain off-grid scaled residual: {diagnostics['max_offgrid_scaled_residual']:.3e}.",
             f"Simulated-range off-grid scaled residual: {diagnostics['max_offgrid_scaled_residual_on_simulated_range']:.3e}.",
             f"Largest full-baseline-domain relative PD change: {max(x['max_relative_pd_difference_on_baseline_domain'] for x in checks):.3%}.",
             "This far-left-boundary sensitivity is not a claim of uniform global price accuracy.",
             "See summary.json and README.txt for numerical accuracy and rounded-calibration limitations."]
    (out/"numerical_summary.txt").write_text("\n".join(summary)+"\n")
    print("\n".join(summary),flush=True)


if __name__=="__main__":
    main()
