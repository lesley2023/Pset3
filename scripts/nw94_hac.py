"""Reusable numpy-only port of the Pset2 centered-vector NW94 routine.

Default preserves Q1(e) calculations; Q2(e) explicitly selects denominator T.
"""
import math
import numpy as np


def nw94_hac(scores, denominator="T-lag"):
    """Port Pset2 moment_hac + newey_west_1994, independent of sibling repo.

    Equal unit weights on ALL moment columns select one common L.
    Pilot and final lags: ceiling. Center scores; denominator T-lag; no
    prewhitening or finite-sample correction. Optional denominator="T" uses T
    for pilot and final autocovariances, as required by revised Q2(e). Fail rather than repair a bad HAC.
    """
    if denominator not in ("T", "T-lag"):
        raise ValueError("denominator must be T or T-lag")
    centered = scores - scores.mean(axis=0)
    n = len(scores)
    projection = centered.sum(axis=1)
    pilot = min(math.ceil(4 * (n / 100.0) ** (2 / 9)), n - 1)
    acov = np.array([np.dot(projection[j:], projection[:n-j]) / (n if denominator == "T" else n-j)
                     for j in range(pilot + 1)])
    s0 = float(acov[0] + 2 * acov[1:].sum())
    s1 = float(2 * np.dot(np.arange(1, pilot + 1), acov[1:]))
    if not np.isfinite(s0) or abs(s0) < 1e-14:
        raise ValueError('Undefined NW94 pilot s0; no automatic bandwidth fallback')
    bandwidth = float(1.1447 * ((s1 / s0) ** 2 * n) ** (1 / 3))
    lag = min(math.ceil(bandwidth), n - 1)
    hac = np.einsum('ti,tj->ij', centered, centered) / n
    for ell in range(1, lag + 1):
        gamma = np.einsum('ti,tj->ij', centered[ell:], centered[:-ell]) / (n if denominator == "T" else n-ell)
        hac += (1 - ell / (lag + 1)) * (gamma + gamma.T)
    hac = (hac + hac.T) / 2
    if not np.isfinite(hac).all() or np.linalg.eigvalsh(hac).min() <= 0:
        raise ValueError('Non-positive HAC matrix under requested convention')
    return hac, lag, dict(pilot=pilot, s0=s0, s1=s1, bandwidth=bandwidth,
                          projection_weights=[1.0] * scores.shape[1], denominator=denominator)
