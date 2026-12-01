"""Visualize per-node waiting, service, and response time distributions from node_samples.json."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


_METRICS: Dict[str, Tuple[str, str]] = {
    "wait": ("wait_times", "Waiting Time (W_q)"),
    "service": ("service_times", "Service Time (S)"),
    "response": ("response_times", "Response Time (W)"),
}


def plot_node_timings(
    run_dir: Path,
    node_ids: Optional[List[int]] = None,
    metric: str = "all",
    out_dir: Optional[Path] = None,
    show: bool = False,
) -> List[Path]:
    """Generate PNG charts for selected nodes from <run_dir>/node_samples.json."""
    samples_path = Path(run_dir) / "node_samples.json"
    if not samples_path.exists():
        raise FileNotFoundError(
            f"Missing '{samples_path}'. Re-run simulation with save_node_samples=True (default)."
        )

    all_nodes: Dict[str, dict] = json.loads(samples_path.read_text(encoding="utf-8"))
    selected_keys = [str(nid) for nid in node_ids] if node_ids else list(all_nodes.keys())

    metric_keys = list(_METRICS.keys()) if metric == "all" else [metric]
    plots_dir = Path(out_dir) if out_dir else Path(run_dir) / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: List[Path] = []
    for key in selected_keys:
        if key not in all_nodes:
            raise KeyError(f"Node ID '{key}' not found in {samples_path}. Available: {list(all_nodes.keys())}")
        node_data = all_nodes[key]
        node_name = node_data.get("name", f"Node_{key}")

        n_cols = len(metric_keys)
        fig, axes = plt.subplots(1, n_cols, figsize=(5.2 * n_cols, 4.2), squeeze=False)
        fig.suptitle(f"Node {key} ({node_name}) — Frequency vs Time", fontsize=13, fontweight="bold")

        for col, m_key in enumerate(metric_keys):
            field_name, title = _METRICS[m_key]
            vals: List[float] = node_data.get(field_name, [])

            ax = axes[0, col]
            if vals:
                mean_v = statistics.fmean(vals)
                var_v = statistics.variance(vals) if len(vals) > 1 else 0.0
                v_min, v_max = min(vals), max(vals)
                if v_max == v_min:
                    x_centers, counts = [v_min], [len(vals)]
                else:
                    n_bins = min(40, max(10, int(len(vals) ** 0.5)))
                    step = (v_max - v_min) / n_bins
                    counts = [0] * n_bins
                    for v in vals:
                        idx = min(n_bins - 1, int((v - v_min) / step))
                        counts[idx] += 1
                    x_centers = [v_min + (i + 0.5) * step for i in range(n_bins)]

                ax.plot(x_centers, counts, marker="o", markersize=4, linewidth=1.6, color="steelblue")
                ax.axvline(mean_v, color="red", linestyle="--", linewidth=1.2, label=f"Mean={mean_v:.4f}")
                ax.set_title(f"{title} (n={len(vals)}, Var={var_v:.4f})")
                ax.set_xlabel("Time (s)")
                ax.set_ylabel("Frequency")
                ax.legend(loc="upper right", fontsize=8)
                ax.grid(alpha=0.25)
            else:
                ax.set_title(f"{title} (no samples)")

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        out_file = plots_dir / f"node_{key}_{metric}.png"
        fig.savefig(out_file, dpi=140)
        if show:
            matplotlib.use("TkAgg", force=False)
            plt.show()
        plt.close(fig)
        saved_paths.append(out_file)

    return saved_paths


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint: python -m edge_gateway.visualize <run_dir> [--nodes 1 2 | -all] [--metric all]."""
    parser = argparse.ArgumentParser(description="Visualize per-node job timings from node_samples.json.")
    parser.add_argument("run_dir", type=Path, help="Simulation output directory containing node_samples.json.")
    parser.add_argument("--nodes", type=int, nargs="*", default=None, help="Node IDs to plot (default: all).")
    parser.add_argument(
        "-a",
        "--all",
        "-all",
        action="store_true",
        dest="all_nodes",
        help="Plot all nodes in node_samples.json.",
    )
    parser.add_argument(
        "--metric",
        choices=["all", "wait", "service", "response"],
        default="all",
        help="Metric to plot (default: all).",
    )
    parser.add_argument("-o", "--out-dir", type=Path, default=None, help="Output directory for PNG plots.")
    parser.add_argument("--show", action="store_true", help="Display plots interactively.")
    args = parser.parse_args(argv)

    paths = plot_node_timings(
        run_dir=args.run_dir,
        node_ids=None if args.all_nodes else args.nodes,
        metric=args.metric,
        out_dir=args.out_dir,
        show=args.show,
    )
    for p in paths:
        print(f"Saved plot: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
