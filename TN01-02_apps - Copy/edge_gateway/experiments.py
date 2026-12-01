"""Batch Experiment Runner: 72-Case Full Factorial, 4-Way ANOVA, 95% CI Aggregation, and Plots.

Runtime Notice (Wall-Clock Time):
    The default full-factorial sweep executes 72 unique configurations x 5 replications
    = 360 independent simulation runs at horizon H = 10000 s.
    On 12 parallel workers (`min(os.cpu_count(), 12)`), this takes ~30 minutes
    (~16-20 s/rep for Nominal Poisson, ~30-40 s/rep for Storm MMPP-2 due to ~2x event
    volume and retries).
    For quick verification or development checks, filter scenarios or shorten H/r:
        python -m edge_gateway.experiments --scenarios baseline -r 2 -H 1000
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import copy
import csv
import itertools
import json
import math
import os
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .config_loader import validate_config_dict
from .runner import run_from_config, write_json_atomic

# Two-sided 95% Student-t critical values (alpha = 0.05) for df = 1..30
_T_CRIT_95: Dict[int, float] = {
    1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
    6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
    11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
    16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086,
    21: 2.080, 22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060,
    26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042,
}

_CONFIG_DIR = Path(__file__).resolve().parents[1] / "configs"
_FIXED_AI_CAPACITY = 25.0
_WORKLOAD_LEVELS: Tuple[str, ...] = ("nominal", "storm")
_C2_LEVELS: Tuple[int, ...] = (1, 2, 4)
_K5_LEVELS: Tuple[int, ...] = (2, 4, 8, 16)
_CLOUD_LEVELS: Tuple[Tuple[str, float, float], ...] = (
    ("strong_4g", 10.0, 0.01),
    ("medium_4g", 5.0, 0.05),
    ("weak_4g", 2.0, 0.20),
)
_ANOVA_METRICS: Tuple[str, ...] = (
    "goodput",
    "P_O7",
    "T_react_mean",
    "T_total_mean",
    "T_loop_mean",
    "loss_S5",
    "cmd_success_rate",
)


def _ci95(values: List[float]) -> Dict[str, Optional[float]]:
    clean = [v for v in values if v is not None and not math.isnan(v)]
    n = len(clean)
    if n == 0:
        return {"n": 0, "mean": None, "std": None, "ci95_half": None}
    mean_v = statistics.fmean(clean)
    if n == 1:
        return {"n": 1, "mean": mean_v, "std": 0.0, "ci95_half": 0.0}
    std_v = statistics.stdev(clean)
    t_val = _T_CRIT_95.get(n - 1, 1.96)
    half = t_val * std_v / math.sqrt(n)
    return {"n": n, "mean": mean_v, "std": std_v, "ci95_half": half}


def _extract_rep_metrics(summary: Dict[str, Any]) -> Dict[str, Optional[float]]:
    sink = summary["sink_stats"]
    ns = summary["node_stats"]
    op = sink["outcome_probs"]
    return {
        "throughput": float(sink["throughput"]),
        "goodput": float(sink["goodput"]),
        "P_O1": float(op["O1"]),
        "P_O2": float(op["O2"]),
        "P_O3": float(op["O3"]),
        "P_O4": float(op["O4"]),
        "P_O5": float(op["O5"]),
        "P_O6": float(op["O6"]),
        "P_O7": float(op["O7"]),
        "T_react_mean": sink["T_react"]["mean"],
        "T_react_p95": sink["T_react"]["p95"],
        "T_react_p99": sink["T_react"]["p99"],
        "T_total_mean": sink["T_total"]["mean"],
        "T_total_p95": sink["T_total"]["p95"],
        "T_total_p99": sink["T_total"]["p99"],
        "T_loop_mean": sink["T_loop"]["mean"],
        "T_loop_p95": sink["T_loop"]["p95"],
        "T_loop_p99": sink["T_loop"]["p99"],
        "cmd_success_rate": float(sink["cmd_stats"]["success_rate"]),
        "rho_S2": float(ns[2]["utilization"]),
        "rho_S3": float(ns[3]["utilization"]),
        "rho_S5": float(ns[5]["utilization"]),
        "rho_S6": float(ns[6]["utilization"]),
        "Lq_S2": float(ns[2]["mean_queue_length"]),
        "Lq_S5": float(ns[5]["mean_queue_length"]),
        "Er_S2": float(ns[2]["mean_response_time"]),
        "loss_S2": float(ns[2]["loss_probability"]),
        "loss_S5": float(ns[5]["loss_probability"]),
    }


def _set_node_field(raw: Dict[str, Any], node_id: int, field: str, value: Any) -> None:
    for node in raw["nodes"]:
        if node["id"] == node_id:
            node[field] = value
            return
    raise KeyError(f"Node id={node_id} not found in template config")


def _execute_single_rep(
    task: Tuple[str, str, Dict[str, Any], int, int, Optional[float]],
) -> Tuple[str, int, Dict[str, Optional[float]], float]:
    """Validate and run one replication in a worker process, returning elapsed wall-clock seconds."""
    dedup_key, label, template, seed, rep, horizon = task
    t0 = time.perf_counter()
    raw = copy.deepcopy(template)
    raw["run"]["seed"] = seed
    raw["run"]["replication"] = rep
    raw["run"]["save_node_samples"] = False
    raw["run"]["record_trace"] = False
    if horizon is not None:
        raw["run"]["H"] = float(horizon)
    cfg = validate_config_dict(raw)
    summary = run_from_config(cfg, write_outputs=False)
    ver = summary["verification"]
    assert ver["conservation_ok"], f"Conservation failed in {label} rep={rep}"
    assert ver["causality_ok"], f"Causality failed in {label} rep={rep}"
    assert ver["state_invariants_ok"], f"State invariants failed in {label} rep={rep}"
    wall_sec = time.perf_counter() - t0
    return dedup_key, rep, _extract_rep_metrics(summary), wall_sec


def _build_experiment_cases(
    baseline_raw: Dict[str, Any],
    storm_raw: Dict[str, Any],
) -> List[Tuple[str, str, Any, Dict[str, Any], Optional[Dict[str, Any]]]]:
    """Return list of (scenario_group, label, param_value, raw_config_dict, factors)."""
    cases: List[Tuple[str, str, Any, Dict[str, Any], Optional[Dict[str, Any]]]] = []

    # Scenario 1: Baseline (Nominal Poisson)
    cases.append(("baseline", "Nominal Baseline", "baseline", copy.deepcopy(baseline_raw), None))

    # Scenario 2: Study Factor 1 - fixed hardware capacity C_AI = c2 * mu2 = 25.0 s^-1
    for c2 in _C2_LEVELS:
        mu2 = _FIXED_AI_CAPACITY / float(c2)
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 2, "servers", c2)
        _set_node_field(cfg, 2, "mu", mu2)
        cases.append(("factor1_c2", f"c2={c2} (mu2={mu2})", c2, cfg, None))

    # Scenario 3: Study Factor 2 - K5 in {2, 4, 8, 16}
    for k5 in _K5_LEVELS:
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 5, "capacity", k5)
        cases.append(("factor2_k5", f"K5={k5}", k5, cfg, None))

    # Scenario 4: Study Factor 3 - (mu6, p66)
    for tag, mu6, p66 in _CLOUD_LEVELS:
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 6, "mu", mu6)
        cfg["gateway"]["p66"] = p66
        cases.append(("factor3_cloud", f"{tag} (mu6={mu6}, p66={p66})", tag, cfg, None))

    # Scenario 5: Anomaly Storm (MMPP-2)
    cases.append(("storm_mmpp2", "Anomaly Storm (MMPP-2)", "storm", copy.deepcopy(storm_raw), None))

    # Scenario 6: Multi-factor interactions under Anomaly Storm (MMPP-2)
    for c2 in _C2_LEVELS:
        mu2 = _FIXED_AI_CAPACITY / float(c2)
        cfg = copy.deepcopy(storm_raw)
        _set_node_field(cfg, 2, "servers", c2)
        _set_node_field(cfg, 2, "mu", mu2)
        cases.append(("storm_factor1_c2", f"storm c2={c2} (mu2={mu2})", c2, cfg, None))

    for k5 in _K5_LEVELS:
        cfg = copy.deepcopy(storm_raw)
        _set_node_field(cfg, 5, "capacity", k5)
        cases.append(("storm_factor2_k5", f"storm K5={k5}", k5, cfg, None))

    for tag, mu6, p66 in _CLOUD_LEVELS:
        cfg = copy.deepcopy(storm_raw)
        _set_node_field(cfg, 6, "mu", mu6)
        cfg["gateway"]["p66"] = p66
        cases.append(("storm_factor3_cloud", f"storm {tag} (mu6={mu6}, p66={p66})", tag, cfg, None))

    # Scenario 7: Complete 72-case Full Factorial Grid (2 Workload x 3 c2 x 4 K5 x 3 Cloud)
    for w_tag, base_tpl in (("nominal", baseline_raw), ("storm", storm_raw)):
        for c2 in _C2_LEVELS:
            mu2 = _FIXED_AI_CAPACITY / float(c2)
            for k5 in _K5_LEVELS:
                for cloud_tag, mu6, p66 in _CLOUD_LEVELS:
                    cfg = copy.deepcopy(base_tpl)
                    _set_node_field(cfg, 2, "servers", c2)
                    _set_node_field(cfg, 2, "mu", mu2)
                    _set_node_field(cfg, 5, "capacity", k5)
                    _set_node_field(cfg, 6, "mu", mu6)
                    cfg["gateway"]["p66"] = p66
                    label = f"{w_tag} | c2={c2} | K5={k5} | {cloud_tag}"
                    param_val = f"{w_tag}_c{c2}_k{k5}_{cloud_tag}"
                    factors = {
                        "workload": w_tag,
                        "c2": c2,
                        "mu2": mu2,
                        "K5": k5,
                        "cloud": cloud_tag,
                        "mu6": mu6,
                        "p66": p66,
                    }
                    cases.append(("factorial_72", label, param_val, cfg, factors))
    return cases


def _compute_4way_anova(
    cell_reps: Dict[Tuple[str, int, int, str], List[float]],
    metric_name: str,
) -> Optional[Dict[str, Any]]:
    """Compute exact balanced 4-way fixed-effects ANOVA via orthogonal decomposition."""
    factor_names = ("W", "c2", "K5", "Cloud")
    level_tuples: Tuple[Tuple[Any, ...], ...] = (
        _WORKLOAD_LEVELS,
        _C2_LEVELS,
        _K5_LEVELS,
        tuple(tag for tag, _, _ in _CLOUD_LEVELS),
    )
    dims = [len(lv) for lv in level_tuples]
    expected_keys = list(itertools.product(*level_tuples))
    if any(k not in cell_reps for k in expected_keys):
        return None

    rep_counts = {len(cell_reps[k]) for k in expected_keys}
    if len(rep_counts) != 1:
        return None
    r = next(iter(rep_counts))
    if r < 2:
        return None

    all_vals: List[float] = []
    for k in expected_keys:
        vals = cell_reps[k]
        if any(v is None or math.isnan(v) for v in vals):
            return None
        all_vals.extend(vals)

    n_total = len(expected_keys) * r
    grand_mean = statistics.fmean(all_vals)
    ss_total = sum((v - grand_mean) ** 2 for v in all_vals)
    df_total = n_total - 1

    ss_error = 0.0
    for k in expected_keys:
        vals = cell_reps[k]
        cmean = statistics.fmean(vals)
        ss_error += sum((v - cmean) ** 2 for v in vals)
    df_error = len(expected_keys) * (r - 1)
    ms_error = ss_error / df_error

    # Compute R(S) = sum n_S * (marginal_mean - grand_mean)^2 for each non-empty subset S
    r_sums: Dict[Tuple[int, ...], float] = {}
    all_subsets: List[Tuple[int, ...]] = []
    for order in range(1, 5):
        for subset in itertools.combinations(range(4), order):
            all_subsets.append(subset)
            groups: Dict[Tuple[Any, ...], List[float]] = {}
            for k in expected_keys:
                g_key = tuple(k[i] for i in subset)
                groups.setdefault(g_key, []).extend(cell_reps[k])
            n_s = n_total // math.prod(dims[i] for i in subset)
            r_sums[subset] = sum(
                n_s * (statistics.fmean(g_vals) - grand_mean) ** 2
                for g_vals in groups.values()
            )

    # Exact orthogonal SS(S) via inclusion-exclusion over non-empty subsets T <= S
    effects: List[Dict[str, Any]] = []
    for subset in all_subsets:
        ss_val = 0.0
        for sub_len in range(1, len(subset) + 1):
            for t in itertools.combinations(subset, sub_len):
                sign = 1.0 if ((len(subset) - sub_len) % 2 == 0) else -1.0
                ss_val += sign * r_sums[t]
        assert ss_val >= -1e-9, f"Negative SS ({ss_val}) in {metric_name} for {subset}"
        if abs(ss_val) < 1e-12 or ss_val < 0.0:
            ss_val = 0.0
        df_s = math.prod(dims[i] - 1 for i in subset)
        ms_s = ss_val / df_s
        f_stat = (ms_s / ms_error) if ms_error > 0.0 else None
        pct_var = (100.0 * ss_val / ss_total) if ss_total > 0.0 else 0.0
        effects.append(
            {
                "effect": "*".join(factor_names[i] for i in subset),
                "order": len(subset),
                "df": df_s,
                "ss": ss_val,
                "ms": ms_s,
                "pct_var": pct_var,
                "f_stat": f_stat,
            }
        )

    explained_ss = sum(e["ss"] for e in effects)
    assert abs(explained_ss + ss_error - ss_total) <= 1e-6 * max(1.0, ss_total), (
        f"ANOVA orthogonality check failed for {metric_name}: "
        f"{explained_ss} + {ss_error} != {ss_total}"
    )

    return {
        "metric": metric_name,
        "N": n_total,
        "r": r,
        "grand_mean": grand_mean,
        "ss_total": ss_total,
        "df_total": df_total,
        "ss_error": ss_error,
        "df_error": df_error,
        "ms_error": ms_error,
        "error_pct_var": (100.0 * ss_error / ss_total) if ss_total > 0.0 else 0.0,
        "effects": effects,
    }


def run_experiments(
    output_dir: Path,
    replications: int = 5,
    horizon: Optional[float] = None,
    seed: int = 42,
    selected_scenarios: Optional[List[str]] = None,
    workers: Optional[int] = None,
) -> Dict[str, Any]:
    """Run all Gateway scenarios across replications, save CSV/JSON, and generate plots."""
    sample_raw = json.loads((_CONFIG_DIR / "sample_config.json").read_text(encoding="utf-8"))
    baseline_raw = copy.deepcopy(sample_raw)
    # Enforce exact Part I baseline configuration (tab:baseline_params)
    for node_id, mu_val, srv_val, cap_val in (
        (1, 50.0, 1, 32),
        (2, 12.5, 2, 16),
        (3, 40.0, 1, 64),
        (4, 100.0, 1, "inf"),
        (5, 2.5, 1, 8),
        (6, 5.0, 4, "inf"),
    ):
        _set_node_field(baseline_raw, node_id, "mu", mu_val)
        _set_node_field(baseline_raw, node_id, "servers", srv_val)
        _set_node_field(baseline_raw, node_id, "capacity", cap_val)

    baseline_raw["gateway"].update(
        {
            "p_err": 0.05,
            "p23": 0.85,
            "p24": 0.05,
            "p25": 0.10,
            "p55": 0.15,
            "p54": 0.0,
            "p53": 0.85,
            "p66": 0.05,
            "lambda_cmd": 0.5,
            "r_v": 3,
            "T_v": 1.5,
            "r_c": 2,
            "T_c": 3.0,
            "D_react": 2.0,
            "D_total": 5.0,
        }
    )
    baseline_raw["run"]["H"] = 10000.0

    storm_raw = copy.deepcopy(baseline_raw)
    storm_raw["sources"][0]["distribution"] = "mmpp2"
    storm_raw["sources"][0]["rate"] = [5.0, 25.0]
    storm_raw["sources"][0]["scenario_config"] = {
        "rates": [5.0, 25.0],
        "transition_matrix": [[-0.05, 0.05], [0.20, -0.20]],
        "initial_state": 0,
        "branch_profiles": [[0.85, 0.05, 0.10], [0.10, 0.40, 0.50]],
    }
    all_cases = _build_experiment_cases(baseline_raw, storm_raw)

    if selected_scenarios:
        allowed = set(selected_scenarios)
        all_cases = [c for c in all_cases if c[0] in allowed]

    # Deduplicate identical deterministic configs (e.g. OFAT/Storm slices already inside factorial_72)
    unique_tasks: List[Tuple[str, str, Dict[str, Any], int, int, Optional[float]]] = []
    seen_runs: set[Tuple[str, int]] = set()
    case_keys: List[str] = []
    for _group, label, _param_val, template, _factors in all_cases:
        dedup_key = json.dumps(template, sort_keys=True)
        case_keys.append(dedup_key)
        for rep in range(replications):
            if (dedup_key, rep) not in seen_runs:
                seen_runs.add((dedup_key, rep))
                unique_tasks.append((dedup_key, label, template, seed, rep, horizon))

    t_batch_start = time.perf_counter()
    unique_configs = len(set(case_keys))
    max_workers = workers if workers is not None else min(os.cpu_count() or 1, 12)
    print(
        f"Running {len(unique_tasks)} unique simulation runs "
        f"({unique_configs} unique configs x {replications} reps) on {max_workers} workers..."
    )
    eff_horizon = (
        float(horizon)
        if horizon is not None
        else (max(float(c[3]["run"]["H"]) for c in all_cases) if all_cases else 0.0)
    )
    if len(unique_tasks) >= 100 and eff_horizon >= 5000.0:
        print(
            "[Notice] Large batch at H >= 5000 s (~25-35 min wall-clock time on 12 workers for 360 runs). "
            "Use --scenarios / -H / -r for quick checks."
        )

    t_sim_start = time.perf_counter()
    cached_metrics: Dict[Tuple[str, int], Dict[str, Optional[float]]] = {}
    cached_wall: Dict[Tuple[str, int], float] = {}
    if max_workers <= 1 or len(unique_tasks) <= 1:
        for task in unique_tasks:
            dk, rep, metrics, wall_sec = _execute_single_rep(task)
            cached_metrics[(dk, rep)] = metrics
            cached_wall[(dk, rep)] = wall_sec
    else:
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            for dk, rep, metrics, wall_sec in pool.map(_execute_single_rep, unique_tasks):
                cached_metrics[(dk, rep)] = metrics
                cached_wall[(dk, rep)] = wall_sec
    sim_wall_time_sec = time.perf_counter() - t_sim_start
    cumulative_cpu_time_sec = sum(cached_wall.values())

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []
    factorial_cell_reps: Dict[str, Dict[Tuple[str, int, int, str], List[float]]] = {
        m: {} for m in _ANOVA_METRICS
    }

    for (group, label, param_val, template, factors), dedup_key in zip(all_cases, case_keys):
        rep_metrics = [cached_metrics[(dedup_key, rep)] for rep in range(replications)]
        rep_walls = [cached_wall[(dedup_key, rep)] for rep in range(replications)]
        metric_keys = list(rep_metrics[0].keys())
        agg = {
            m: _ci95([rm[m] for rm in rep_metrics if rm[m] is not None])  # type: ignore[arg-type]
            for m in metric_keys
        }
        entry: Dict[str, Any] = {
            "scenario": group,
            "label": label,
            "param_value": param_val,
            "replications": replications,
            "horizon": float(horizon if horizon is not None else template["run"]["H"]),
            "wall_time_sec": {
                "mean": round(statistics.fmean(rep_walls), 3),
                "sum": round(sum(rep_walls), 3),
                "min": round(min(rep_walls), 3),
                "max": round(max(rep_walls), 3),
            },
            "metrics": agg,
        }
        if factors is not None:
            entry["factors"] = factors
            cell_key = (factors["workload"], int(factors["c2"]), int(factors["K5"]), factors["cloud"])
            for m in _ANOVA_METRICS:
                vals = [rm[m] for rm in rep_metrics]
                if all(v is not None for v in vals):
                    factorial_cell_reps[m][cell_key] = [float(v) for v in vals]  # type: ignore[arg-type]
        results.append(entry)
        print(f"Completed: [{group}] {label} ({replications} reps)")

    anova_results: Dict[str, Any] = {}
    if replications >= 2:
        for m in _ANOVA_METRICS:
            res = _compute_4way_anova(factorial_cell_reps[m], m)
            if res is not None:
                anova_results[m] = res

    payload: Dict[str, Any] = {
        "seed": seed,
        "replications": replications,
        "unique_configs": unique_configs,
        "unique_runs": len(unique_tasks),
        "workers": max_workers,
        "wall_time_sec": 0.0,
        "wall_time_min": 0.0,
        "sim_wall_time_sec": round(sim_wall_time_sec, 3),
        "cumulative_cpu_time_sec": round(cumulative_cpu_time_sec, 3),
        "results": results,
    }
    if anova_results:
        payload["anova"] = anova_results
    _write_csv_summary(out_path / "experiments_summary.csv", results)
    _write_factorial_csv(out_path / "experiments_factorial_72.csv", results)
    if anova_results:
        _write_anova_csv(out_path / "experiments_anova.csv", anova_results)
    plots = _generate_plots(out_path / "plots", results, anova_results)
    total_wall_sec = time.perf_counter() - t_batch_start
    payload["wall_time_sec"] = round(total_wall_sec, 3)
    payload["wall_time_min"] = round(total_wall_sec / 60.0, 2)
    payload["plots"] = [str(p) for p in plots]
    write_json_atomic(out_path / "experiments_summary.json", payload)
    print(
        f"Completed {len(unique_tasks)} unique runs in "
        f"{total_wall_sec:.2f} s ({total_wall_sec / 60.0:.2f} min) on {max_workers} workers."
    )
    return payload


def _write_csv_summary(csv_path: Path, results: List[Dict[str, Any]]) -> None:
    if not results:
        return
    metric_keys = list(results[0]["metrics"].keys())
    headers = ["scenario", "label", "param_value", "replications", "horizon"]
    for m in metric_keys:
        headers.extend([f"{m}_mean", f"{m}_ci95"])

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for row in results:
            vals: List[Any] = [
                row["scenario"],
                row["label"],
                row["param_value"],
                row["replications"],
                row["horizon"],
            ]
            for m in metric_keys:
                st = row["metrics"][m]
                vals.extend([st["mean"], st["ci95_half"]])
            writer.writerow(vals)


def _write_factorial_csv(csv_path: Path, results: List[Dict[str, Any]]) -> None:
    fact_rows = [r for r in results if r["scenario"] == "factorial_72" and "factors" in r]
    if not fact_rows:
        return
    metric_keys = list(fact_rows[0]["metrics"].keys())
    headers = ["workload", "c2", "mu2", "K5", "cloud", "mu6", "p66", "replications", "horizon"]
    for m in metric_keys:
        headers.extend([f"{m}_mean", f"{m}_ci95"])

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for row in fact_rows:
            f = row["factors"]
            vals: List[Any] = [
                f["workload"],
                f["c2"],
                f["mu2"],
                f["K5"],
                f["cloud"],
                f["mu6"],
                f["p66"],
                row["replications"],
                row["horizon"],
            ]
            for m in metric_keys:
                st = row["metrics"][m]
                vals.extend([st["mean"], st["ci95_half"]])
            writer.writerow(vals)


def _write_anova_csv(csv_path: Path, anova_results: Dict[str, Any]) -> None:
    if not anova_results:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "effect", "order", "df", "ss", "ms", "pct_var", "f_stat"])
        for metric_name, anova in anova_results.items():
            for eff in anova["effects"]:
                writer.writerow(
                    [
                        metric_name,
                        eff["effect"],
                        eff["order"],
                        eff["df"],
                        eff["ss"],
                        eff["ms"],
                        eff["pct_var"],
                        eff["f_stat"],
                    ]
                )
            writer.writerow(
                [
                    metric_name,
                    "Error",
                    0,
                    anova["df_error"],
                    anova["ss_error"],
                    anova["ms_error"],
                    anova["error_pct_var"],
                    "",
                ]
            )
            writer.writerow(
                [
                    metric_name,
                    "Total",
                    -1,
                    anova["df_total"],
                    anova["ss_total"],
                    "",
                    100.0,
                    "",
                ]
            )


def _generate_plots(
    plots_dir: Path,
    results: List[Dict[str, Any]],
    anova_results: Optional[Dict[str, Any]] = None,
) -> List[Path]:
    plots_dir.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []
    by_group: Dict[str, List[Dict[str, Any]]] = {}
    for r in results:
        by_group.setdefault(r["scenario"], []).append(r)

    # 1. Study Factor 1: fixed-capacity Edge AI worker allocation (C_AI = c2 * mu2 = 25.0 s^-1)
    if "factor1_c2" in by_group:
        rows = by_group["factor1_c2"]
        xs = [f"c2={r['param_value']}\n(mu2={_FIXED_AI_CAPACITY / float(r['param_value']):g})" for r in rows]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.3))
        fig.suptitle(
            "Study Factor 1: Fixed-Capacity Edge AI Allocation (C_AI = c2 * mu2 = 25.0 s^-1)",
            fontsize=12.5,
            fontweight="bold",
        )

        tr_mean = [r["metrics"]["T_react_mean"]["mean"] for r in rows]
        tr_ci = [r["metrics"]["T_react_mean"]["ci95_half"] for r in rows]
        tt_mean = [r["metrics"]["T_total_mean"]["mean"] for r in rows]
        tt_ci = [r["metrics"]["T_total_mean"]["ci95_half"] for r in rows]
        ax1.errorbar(xs, tr_mean, yerr=tr_ci, marker="o", capsize=4, label="E[T_react] ± 95% CI")
        ax1.errorbar(xs, tt_mean, yerr=tt_ci, marker="s", capsize=4, linestyle="--", label="E[T_total] ± 95% CI")
        ax1.set_xlabel("Worker Allocation (c2, mu2)")
        ax1.set_ylabel("Mean Latency (s)")
        ax1.set_title("Local Reaction & End-to-End Delay")
        ax1.legend()
        ax1.grid(alpha=0.3)

        lq2 = [r["metrics"]["Lq_S2"]["mean"] for r in rows]
        lq2_ci = [r["metrics"]["Lq_S2"]["ci95_half"] for r in rows]
        rho2 = [r["metrics"]["rho_S2"]["mean"] * 100.0 for r in rows]
        ax2.errorbar(xs, lq2, yerr=lq2_ci, marker="o", capsize=4, color="tab:blue", label="Mean Queue Lq_S2")
        ax2.set_xlabel("Worker Allocation (c2, mu2)")
        ax2.set_ylabel("Mean Queue Length Lq_S2 (jobs)", color="tab:blue")
        ax2_r = ax2.twinx()
        ax2_r.plot(xs, rho2, marker="^", linestyle="--", color="tab:orange", label="Utilization rho_S2 (%)")
        ax2_r.set_ylabel("Utilization rho_S2 (%)", color="tab:orange")
        ax2_r.set_ylim(0.0, 35.0)
        ax2.set_title("S2 Queue Length vs Utilization")
        ax2.grid(alpha=0.3)

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        p = plots_dir / "factor1_c2_scaling.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    # 2. Study Factor 2: K5 trade-off
    if "factor2_k5" in by_group:
        rows = by_group["factor2_k5"]
        xs = [str(r["param_value"]) for r in rows]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2))
        fig.suptitle("Study Factor 2: Valve Buffer Capacity (K5) Trade-off", fontsize=13, fontweight="bold")

        po2 = [r["metrics"]["P_O2"]["mean"] * 100.0 for r in rows]
        goodput = [r["metrics"]["goodput"]["mean"] for r in rows]
        ax1.plot(xs, po2, marker="o", color="tab:red", label="P(O2) (%)")
        ax1.set_xlabel("K5 (capacity)")
        ax1.set_ylabel("Intervention Failure P(O2) (%)", color="tab:red")
        ax1_r = ax1.twinx()
        ax1_r.plot(xs, goodput, marker="s", linestyle="--", color="tab:green", label="Goodput (jobs/s)")
        ax1_r.set_ylabel("Goodput O7 (jobs/s)", color="tab:green")
        ax1.set_title("Failure P(O2) vs Goodput")
        ax1.grid(alpha=0.3)

        tr_mean = [r["metrics"]["T_react_mean"]["mean"] for r in rows]
        tr_ci = [r["metrics"]["T_react_mean"]["ci95_half"] for r in rows]
        tr_p95 = [r["metrics"]["T_react_p95"]["mean"] for r in rows]
        ax2.errorbar(xs, tr_mean, yerr=tr_ci, marker="o", capsize=4, label="E[T_react] ± 95% CI")
        ax2.plot(xs, tr_p95, marker="s", linestyle="--", label="p95(T_react)")
        ax2.axhline(2.0, color="red", linestyle=":", linewidth=1.2, label="D_react = 2.0 s")
        ax2.set_xlabel("K5 (capacity)")
        ax2.set_ylabel("Time (s)")
        ax2.set_title("Reaction Time vs Deadline")
        ax2.legend()
        ax2.grid(alpha=0.3)

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        p = plots_dir / "factor2_k5_tradeoff.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    # 3. Study Factor 3: Cloud quality (T_react vs T_loop)
    if "factor3_cloud" in by_group:
        rows = by_group["factor3_cloud"]
        xs = [str(r["param_value"]) for r in rows]
        fig, ax = plt.subplots(figsize=(7.5, 4.4))
        t_react = [r["metrics"]["T_react_mean"]["mean"] for r in rows]
        t_react_ci = [r["metrics"]["T_react_mean"]["ci95_half"] for r in rows]
        t_loop = [r["metrics"]["T_loop_mean"]["mean"] for r in rows]
        t_loop_ci = [r["metrics"]["T_loop_mean"]["ci95_half"] for r in rows]
        ax.errorbar(xs, t_react, yerr=t_react_ci, marker="o", capsize=4, label="Local E[T_react] ± 95% CI")
        ax.errorbar(xs, t_loop, yerr=t_loop_ci, marker="s", capsize=4, label="Cloud E[T_loop] ± 95% CI")
        ax.set_title("Study Factor 3: Local Reaction (T_react) vs Cloud Loop (T_loop)", fontweight="bold")
        ax.set_xlabel("WAN/Cloud Regime")
        ax.set_ylabel("Mean Delay (s)")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        p = plots_dir / "factor3_cloud_treact_vs_tloop.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    # 4. Baseline vs Anomaly Storm (MMPP-2)
    if "baseline" in by_group and "storm_mmpp2" in by_group:
        b = by_group["baseline"][0]["metrics"]
        s = by_group["storm_mmpp2"][0]["metrics"]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2))
        fig.suptitle("Workload Comparison: Nominal Baseline vs Anomaly Storm (MMPP-2)", fontsize=13, fontweight="bold")

        o_keys = [f"P_O{k}" for k in range(1, 8)]
        o_labels = [f"O{k}" for k in range(1, 8)]
        x_pos = list(range(len(o_keys)))
        w = 0.36
        b_vals = [b[k]["mean"] * 100.0 for k in o_keys]
        s_vals = [s[k]["mean"] * 100.0 for k in o_keys]
        ax1.bar([x - w / 2 for x in x_pos], b_vals, width=w, label="Nominal Baseline")
        ax1.bar([x + w / 2 for x in x_pos], s_vals, width=w, label="Storm MMPP-2")
        ax1.set_xticks(x_pos)
        ax1.set_xticklabels(o_labels)
        ax1.set_ylabel("Percentage (%)")
        ax1.set_title("Outcome Distribution (O1–O7)")
        ax1.legend()
        ax1.grid(axis="y", alpha=0.3)

        l_keys = ["T_react_mean", "T_react_p95", "T_total_mean", "T_total_p95"]
        l_labels = ["E[T_react]", "p95(T_react)", "E[T_total]", "p95(T_total)"]
        lx = list(range(len(l_keys)))
        ax2.bar([x - w / 2 for x in lx], [b[k]["mean"] for k in l_keys], width=w, label="Nominal Baseline")
        ax2.bar([x + w / 2 for x in lx], [s[k]["mean"] for k in l_keys], width=w, label="Storm MMPP-2")
        ax2.set_xticks(lx)
        ax2.set_xticklabels(l_labels)
        ax2.set_ylabel("Time (s)")
        ax2.set_title("Reaction & End-to-End Delay")
        ax2.legend()
        ax2.grid(axis="y", alpha=0.3)

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        p = plots_dir / "workload_nominal_vs_storm.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    # 5. Multi-factor Interaction: Nominal vs Storm across c2, K5, and Cloud
    if (
        "factor1_c2" in by_group
        and "storm_factor1_c2" in by_group
        and "factor2_k5" in by_group
        and "storm_factor2_k5" in by_group
    ):
        has_cloud = "factor3_cloud" in by_group and "storm_factor3_cloud" in by_group
        if has_cloud:
            fig, axes = plt.subplots(1, 3, figsize=(14.2, 4.3))
            ax1, ax2, ax3 = axes
        else:
            fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.3))
            ax1, ax2 = axes
            ax3 = None
        fig.suptitle(
            "Multi-Factor Interaction: Study Factors under Nominal vs Anomaly Storm (MMPP-2)",
            fontsize=12.5,
            fontweight="bold",
        )

        n_c2 = by_group["factor1_c2"]
        s_c2 = by_group["storm_factor1_c2"]
        xs_c2 = [f"c2={r['param_value']}\n(mu2={_FIXED_AI_CAPACITY / float(r['param_value']):g})" for r in n_c2]
        ax1.errorbar(
            xs_c2,
            [r["metrics"]["T_total_mean"]["mean"] for r in n_c2],
            yerr=[r["metrics"]["T_total_mean"]["ci95_half"] for r in n_c2],
            marker="o", capsize=4, label="Nominal E[T_total]",
        )
        ax1.errorbar(
            xs_c2,
            [r["metrics"]["T_total_mean"]["mean"] for r in s_c2],
            yerr=[r["metrics"]["T_total_mean"]["ci95_half"] for r in s_c2],
            marker="s", capsize=4, linestyle="--", label="Storm E[T_total]",
        )
        ax1.set_xlabel("Edge AI Allocation (C_AI = 25.0 s^-1)")
        ax1.set_ylabel("Mean End-to-End Delay (s)")
        ax1.set_title("c2 x Workload Interaction")
        ax1.legend()
        ax1.grid(alpha=0.3)

        n_k5 = by_group["factor2_k5"]
        s_k5 = by_group["storm_factor2_k5"]
        xs_k5 = [str(r["param_value"]) for r in n_k5]
        ax2.plot(
            xs_k5,
            [r["metrics"]["loss_S5"]["mean"] * 100.0 for r in n_k5],
            marker="o", label="Nominal Loss S5 (%)",
        )
        ax2.plot(
            xs_k5,
            [r["metrics"]["loss_S5"]["mean"] * 100.0 for r in s_k5],
            marker="s", linestyle="--", label="Storm Loss S5 (%)",
        )
        ax2.set_xlabel("Valve Buffer Capacity K5")
        ax2.set_ylabel("S5 Loss Probability (%)")
        ax2.set_title("K5 x Workload Interaction")
        ax2.legend()
        ax2.grid(alpha=0.3)

        if ax3 is not None:
            cloud_label_map = {
                "strong_4g": "Strong 4G\n(10, 0.01)",
                "medium_4g": "Medium 4G\n(5, 0.05)",
                "weak_4g": "Weak 4G\n(2, 0.20)",
            }
            n_cl = by_group["factor3_cloud"]
            s_cl = by_group["storm_factor3_cloud"]
            xs_cl = [cloud_label_map.get(str(r["param_value"]), str(r["param_value"])) for r in n_cl]
            ax3.errorbar(
                xs_cl,
                [r["metrics"]["P_O7"]["mean"] * 100.0 for r in n_cl],
                yerr=[r["metrics"]["P_O7"]["ci95_half"] * 100.0 for r in n_cl],
                marker="o", capsize=4, label="Nominal P(O7) (%)",
            )
            ax3.errorbar(
                xs_cl,
                [r["metrics"]["P_O7"]["mean"] * 100.0 for r in s_cl],
                yerr=[r["metrics"]["P_O7"]["ci95_half"] * 100.0 for r in s_cl],
                marker="s", capsize=4, linestyle="--", label="Storm P(O7) (%)",
            )
            ax3.set_xlabel("WAN/Cloud Regime (mu6, p66)")
            ax3.set_ylabel("Completion Rate P(O7) (%)")
            ax3.set_title("Cloud x Workload Interaction")
            ax3.legend()
            ax3.grid(alpha=0.3)

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        p = plots_dir / "interaction_storm_factors.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    # 6. 72-Case Full Factorial Heatmap & 4-Way ANOVA Allocation of Variation
    if "factorial_72" in by_group and anova_results:
        fact_rows = [r for r in by_group["factorial_72"] if "factors" in r]
        cloud_order = [tag for tag, _, _ in _CLOUD_LEVELS]
        cloud_titles = {"strong_4g": "Strong 4G", "medium_4g": "Medium 4G", "weak_4g": "Weak 4G"}
        regime_rows = [(w, cl) for w in _WORKLOAD_LEVELS for cl in cloud_order]

        grid: List[List[float]] = []
        for w, cl in regime_rows:
            row_vals: List[float] = []
            for k5 in _K5_LEVELS:
                vals = [
                    r["metrics"]["P_O7"]["mean"] * 100.0
                    for r in fact_rows
                    if r["factors"]["workload"] == w
                    and r["factors"]["cloud"] == cl
                    and int(r["factors"]["K5"]) == k5
                ]
                row_vals.append(statistics.fmean(vals) if vals else float("nan"))
            grid.append(row_vals)

        fig, (ax1, ax2) = plt.subplots(
            1, 2, figsize=(13.8, 5.2), gridspec_kw={"width_ratios": [1.05, 1.25]}
        )
        fig.suptitle(
            "72-Case Full Factorial: P(O7) Regime Heatmap & 4-Way ANOVA Allocation of Variation",
            fontsize=12.5,
            fontweight="bold",
        )

        im = ax1.imshow(grid, cmap="RdYlGn", vmin=0.0, vmax=100.0, aspect="auto")
        ax1.set_xticks(list(range(len(_K5_LEVELS))))
        ax1.set_xticklabels([f"K5={k5}" for k5 in _K5_LEVELS])
        ax1.set_yticks(list(range(len(regime_rows))))
        ax1.set_yticklabels([f"{w.capitalize()} | {cloud_titles[cl]}" for w, cl in regime_rows])
        ax1.set_xlabel("Valve Buffer Capacity K5")
        ax1.set_title("Mean P(O7) (%) Averaged Across c2")
        for i, row_vals in enumerate(grid):
            for j, val in enumerate(row_vals):
                txt_color = "white" if (val < 22.0 or val > 90.0) else "black"
                ax1.text(j, i, f"{val:.1f}%", ha="center", va="center", color=txt_color, fontsize=9.5, fontweight="bold")
        cbar = fig.colorbar(im, ax=ax1, fraction=0.046, pad=0.04)
        cbar.set_label("P(O7) (%)")

        metric_labels = {
            "goodput": "Goodput",
            "P_O7": "P(O7)",
            "T_react_mean": "E[T_react]",
            "T_total_mean": "E[T_total]",
            "T_loop_mean": "E[T_loop]",
            "loss_S5": "Loss S5",
            "cmd_success_rate": "CMD success",
        }
        present_metrics = [m for m in _ANOVA_METRICS if m in anova_results]
        buckets = [
            ("W", "Workload (W)", "#4e79a7"),
            ("Cloud", "Cloud (S6)", "#e15759"),
            ("K5", "Buffer (K5)", "#59a14f"),
            ("c2", "Edge AI (c2)", "#edc948"),
            ("W*Cloud", "W x Cloud", "#b07aa1"),
            ("W*K5", "W x K5", "#76b7b2"),
            ("other", "Other Interactions", "#ff9da7"),
            ("error", "Replication Error", "#bab0ac"),
        ]
        y_pos = list(range(len(present_metrics)))
        left_vals = [0.0] * len(present_metrics)
        primary_names = {"W", "Cloud", "K5", "c2", "W*Cloud", "W*K5"}

        for key, disp_label, color in buckets:
            widths: List[float] = []
            for m in present_metrics:
                anova = anova_results[m]
                pct_map = {e["effect"]: e["pct_var"] for e in anova["effects"]}
                if key == "other":
                    val = sum(v for k, v in pct_map.items() if k not in primary_names)
                elif key == "error":
                    val = anova["error_pct_var"]
                else:
                    val = pct_map.get(key, 0.0)
                widths.append(val)
            ax2.barh(y_pos, widths, left=left_vals, color=color, label=disp_label, edgecolor="white", linewidth=0.5)
            left_vals = [lv + wv for lv, wv in zip(left_vals, widths)]

        ax2.set_yticks(y_pos)
        ax2.set_yticklabels([metric_labels.get(m, m) for m in present_metrics])
        ax2.invert_yaxis()
        ax2.set_xlim(0.0, 100.0)
        ax2.set_xlabel("Percentage of Total Sum of Squares (%)")
        ax2.set_title("4-Way ANOVA Allocation of Variation")
        ax2.grid(axis="x", alpha=0.3)
        ax2.legend(loc="upper center", bbox_to_anchor=(0.48, -0.14), ncol=4, fontsize=8.2, frameon=True)

        fig.tight_layout(rect=(0, 0.06, 1, 0.92))
        p = plots_dir / "factorial_anova_heatmap.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        saved.append(p)

    return saved


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Gateway 72-case full-factorial & sensitivity experiments.",
        epilog=(
            "Runtime note: default full batch (72 configs x 5 reps = 360 runs at H=10000 s) "
            "takes ~30 min wall-clock time on 12 workers. Quick test example: "
            "python -m edge_gateway.experiments --scenarios baseline -r 2 -H 1000"
        ),
    )
    parser.add_argument("-r", "--replications", type=int, default=5, help="Replications per configuration (default: 5).")
    parser.add_argument("-H", "--horizon", type=float, default=None, help="Override simulation horizon H.")
    parser.add_argument("--seed", type=int, default=42, help="Master PRNG seed (default: 42).")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("output/experiments"), help="Output directory.")
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel worker processes (default: min(CPU count, 12)).",
    )
    parser.add_argument(
        "--scenarios",
        nargs="*",
        choices=[
            "baseline",
            "factor1_c2",
            "factor2_k5",
            "factor3_cloud",
            "storm_mmpp2",
            "storm_factor1_c2",
            "storm_factor2_k5",
            "storm_factor3_cloud",
            "factorial_72",
        ],
        default=None,
        help="Optional subset of scenarios to run.",
    )
    args = parser.parse_args(argv)

    run_experiments(
        output_dir=args.output_dir,
        replications=args.replications,
        horizon=args.horizon,
        seed=args.seed,
        selected_scenarios=args.scenarios,
        workers=args.workers,
    )
    print(f"Experiments saved to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
