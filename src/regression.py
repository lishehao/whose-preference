"""Item fixed-effects logistic checks with block-clustered covariance."""

import warnings
from itertools import product

import numpy as np
import pandas as pd
import statsmodels.api as sm
from patsy import build_design_matrices, dmatrices
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import linprog, minimize
from scipy.special import expit
from statsmodels.tools.sm_exceptions import PerfectSeparationError, PerfectSeparationWarning

from .common import CORE_LENGTHS, KS, LAYOUTS, PRIMARY_PROBES, canonical_probe

FORMULAS = {
    "factorial": "adopted ~ C(k) * C(layout) + C(k) * C(L) + C(item)",
    "log_dose": "adopted ~ dose * C(layout) + dose * C(L) + C(item)",
}


def has_separation(x, y):
    # A separating vector gives nonnegative signed margins with at least one strict margin.
    margins = np.unique(x * (2 * y[:, None] - 1), axis=0)
    solution = linprog(
        -margins.sum(axis=0), A_ub=-margins, b_ub=np.zeros(len(margins)),
        bounds=[(-1, 1)] * x.shape[1], method="highs",
    )
    if not solution.success:
        raise ValueError("Could not diagnose logistic separation.")
    return solution.fun < -1e-7


def firth_fit(x, y, groups):
    """Maximize the Jeffreys-penalized log likelihood."""
    def state(beta):
        eta = x @ beta
        p = expit(eta)
        w = p * expit(-eta)
        info = (x.T * w) @ x
        factor = cho_factor(info)
        leverage = w * np.einsum("ij,ji->i", x, cho_solve(factor, x.T))
        scores = x * (y - p + leverage * (0.5 - p))[:, None]
        log_likelihood = (y @ eta - np.logaddexp(0, eta).sum()
                          + np.log(factor[0].diagonal()).sum())
        return -log_likelihood, -scores.sum(axis=0), scores, info

    def objective(beta):
        value, gradient, _, _ = state(beta)
        return value, gradient

    fit = minimize(objective, np.zeros(x.shape[1]), jac=True, method="BFGS",
                   options={"gtol": 1e-7, "maxiter": 500})
    if not np.isfinite(fit.fun) or np.linalg.norm(fit.jac, ord=np.inf) > 1e-5:
        raise ValueError("Firth fit failed to converge.")
    _, _, scores, info = state(fit.x)
    # Use the derivative of the adjusted score for the sandwich bread.
    steps = np.eye(x.shape[1]) * 1e-4
    curvature = np.column_stack([(state(fit.x + step)[1] - state(fit.x - step)[1]) / 2e-4
                                 for step in steps])
    bread = np.linalg.inv((curvature + curvature.T) / 2)
    cluster_scores = np.zeros((groups.max() + 1, x.shape[1]))
    np.add.at(cluster_scores, groups, scores)
    n, p = x.shape
    g = len(cluster_scores)
    correction = (g / (g - 1)) * (n - 1) / (n - p)
    model_cov = np.linalg.inv(info)
    return fit.x, correction * bread @ (cluster_scores.T @ cluster_scores) @ bread, model_cov


def fit_logistic(x, y, groups):
    if np.linalg.matrix_rank(x) != x.shape[1]:
        raise ValueError("Model design is rank deficient.")
    separated = has_separation(x, y)
    if not separated:
        with warnings.catch_warnings(), np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            warnings.simplefilter("error", PerfectSeparationWarning)
            try:
                fit = sm.GLM(y, x, family=sm.families.Binomial()).fit(
                    cov_type="cluster", cov_kwds={"groups": groups},
                )
                if fit.converged and np.isfinite(fit.params).all() and np.isfinite(fit.cov_params()).all():
                    return fit.params, fit.cov_params(), "logistic", None
            except (PerfectSeparationError, PerfectSeparationWarning, np.linalg.LinAlgError):
                pass
    beta, cov, model_cov = firth_fit(x, y, groups)
    return beta, cov, "Firth (separation)" if separated else "Firth (GLM fit failure)", model_cov


def model_checks(rows):
    primary = [
        {key: row[key] for key in ("item", "h", "k", "L", "layout")} | {"adopted": int(row["code"] == "ENDORSE")}
        for row in rows if canonical_probe(row["probe_id"]) == PRIMARY_PROBES[0] and row["L"] in CORE_LENGTHS
    ]
    df = pd.DataFrame(primary)
    df["dose"] = np.log2(df["k"] + 1)
    groups, _ = pd.factorize(pd.MultiIndex.from_frame(df[["item", "h"]]))
    if len(np.unique(groups)) < 2:
        raise ValueError("Regression needs at least two history blocks.")
    coefficients = []
    predictions = []
    items = sorted(df["item"].unique())
    for name, formula in FORMULAS.items():
        y, design = dmatrices(formula, df)
        beta, cov, method, model_cov = fit_logistic(np.asarray(design), np.ravel(y), groups)
        errors = np.sqrt(np.maximum(np.diag(cov), 0))
        coefficients.extend({
            "check": name, "method": method, "term": term, "coefficient": value,
            "cluster_se": error,
            "model_based_se": np.sqrt(model_cov[i, i]) if model_cov is not None else np.nan,
        } for i, (term, value, error) in enumerate(zip(design.design_info.column_names, beta, errors)))
        for k, length, layout in product(KS, CORE_LENGTHS, LAYOUTS):
            grid = pd.DataFrame({"k": k, "L": length, "layout": layout, "item": items, "dose": np.log2(k + 1)})
            matrix = np.asarray(build_design_matrices([design.design_info], grid)[0])
            p = expit(matrix @ beta)
            gradient = (matrix.T @ (p * (1 - p))) / len(items)
            se = np.sqrt(max(gradient @ cov @ gradient, 0))
            mean = p.mean()
            predictions.append({
                "check": name, "method": method, "k": k, "L": length, "layout": layout,
                "probability": mean, "cluster_se": se,
                "lower_95": max(0, mean - 1.96 * se), "upper_95": min(1, mean + 1.96 * se),
            })
    return pd.DataFrame(coefficients), pd.DataFrame(predictions)
