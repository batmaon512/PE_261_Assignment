"""Phase 3 Batch Experiment Runner: Study Factor Sweeps, 95% CI Aggregation, and Plots."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import copy
import csv
import json
import math
import os
import statistics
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
) -> Tuple[str, int, Dict[str, Optional[float]]]:
    """Validate and run one replication in a worker process."""
    dedup_key, label, template, seed, rep, horizon = task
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
    return dedup_key, rep, _extract_rep_metrics(summary)


def _build_experiment_cases(
    baseline_raw: Dict[str, Any],
    storm_raw: Dict[str, Any],
) -> List[Tuple[str, str, Any, Dict[str, Any]]]:
    """Return list of (scenario_group, label, param_value, raw_config_dict)."""
    cases: List[Tuple[str, str, Any, Dict[str, Any]]] = []

    # Scenario 1: Baseline (Nominal Poisson)
    cases.append(("baseline", "Nominal Baseline", "baseline", copy.deepcopy(baseline_raw)))

    # Scenario 2: Study Factor 1 - fixed hardware capacity C_AI = c2 * mu2 = 25.0 s^-1
    for c2 in (1, 2, 4):
        mu2 = _FIXED_AI_CAPACITY / float(c2)
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 2, "servers", c2)
        _set_node_field(cfg, 2, "mu", mu2)
        cases.append(("factor1_c2", f"c2={c2} (mu2={mu2})", c2, cfg))

    # Scenario 3: Study Factor 2 - K5 in {2, 4, 8, 16}
    for k5 in (2, 4, 8, 16):
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 5, "capacity", k5)
        cases.append(("factor2_k5", f"K5={k5}", k5, cfg))

    # Scenario 4: Study Factor 3 - (mu6, p66)
    for tag, mu6, p66 in (
        ("strong_4g", 10.0, 0.01),
        ("medium_4g", 5.0, 0.05),
        ("weak_4g", 2.0, 0.20),
    ):
        cfg = copy.deepcopy(baseline_raw)
        _set_node_field(cfg, 6, "mu", mu6)
        cfg["gateway"]["p66"] = p66
        cases.append(("factor3_cloud", f"{tag} (mu6={mu6}, p66={p66})", tag, cfg))

    # Scenario 5: Anomaly Storm (MMPP-2)
    cases.append(("storm_mmpp2", "Anomaly Storm (MMPP-2)", "storm", copy.deepcopy(storm_raw)))
    return cases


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

    # Deduplicate identical deterministic configs (e.g. shared control baseline across groups)
    unique_tasks: List[Tuple[str, str, Dict[str, Any], int, int, Optional[float]]] = []
    seen_runs: set[Tuple[str, int]] = set()
    case_keys: List[str] = []
    for _group, label, _param_val, template in all_cases:
        dedup_key = json.dumps(template, sort_keys=True)
        case_keys.append(dedup_key)
        for rep in range(replications):
            if (dedup_key, rep) not in seen_runs:
                seen_runs.add((dedup_key, rep))
                unique_tasks.append((dedup_key, label, template, seed, rep, horizon))

    max_workers = workers if workers is not None else min(os.cpu_count() or 1, 6)
    cached_metrics: Dict[Tuple[str, int], Dict[str, Optional[float]]] = {}
    if max_workers <= 1 or len(unique_tasks) <= 1:
        for task in unique_tasks:
            dk, rep, metrics = _execute_single_rep(task)
            cached_metrics[(dk, rep)] = metrics
    else:
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            for dk, rep, metrics in pool.map(_execute_single_rep, unique_tasks):
                cached_metrics[(dk, rep)] = metrics

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []

    for (group, label, param_val, template), dedup_key in zip(all_cases, case_keys):
        rep_metrics = [cached_metrics[(dedup_key, rep)] for rep in range(replications)]
        metric_keys = list(rep_metrics[0].keys())
        agg = {
            m: _ci95([rm[m] for rm in rep_metrics if rm[m] is not None])  # type: ignore[arg-type]
            for m in metric_keys
        }
        results.append(
            {
                "scenario": group,
                "label": label,
                "param_value": param_val,
                "replications": replications,
                "horizon": float(horizon if horizon is not None else template["run"]["H"]),
                "metrics": agg,
            }
        )
        print(f"Completed: [{group}] {label} ({replications} reps)")

    payload = {
        "seed": seed,
        "replications": replications,
        "results": results,
    }
    write_json_atomic(out_path / "experiments_summary.json", payload)
    _write_csv_summary(out_path / "experiments_summary.csv", results)
    plots = _generate_plots(out_path / "plots", results)
    payload["plots"] = [str(p) for p in plots]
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


def _generate_plots(plots_dir: Path, results: List[Dict[str, Any]]) -> List[Path]:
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

    return saved


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run Phase 3 Gateway sensitivity experiments.")
    parser.add_argument("-r", "--replications", type=int, default=5, help="Replications per configuration (default: 5).")
    parser.add_argument("-H", "--horizon", type=float, default=None, help="Override simulation horizon H.")
    parser.add_argument("--seed", type=int, default=42, help="Master PRNG seed (default: 42).")
    parser.add_argument("-o", "--output-dir", type=Path, default=Path("output/experiments"), help="Output directory.")
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel worker processes (default: min(CPU count, 6)).",
    )
    parser.add_argument(
        "--scenarios",
        nargs="*",
        choices=["baseline", "factor1_c2", "factor2_k5", "factor3_cloud", "storm_mmpp2"],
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
