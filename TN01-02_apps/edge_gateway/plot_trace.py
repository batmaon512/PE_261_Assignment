"""Plot per-node jobs in queue, in service, and total in station over time from trace.jsonl and summary.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load_summary(summary_path: Path) -> Dict[str, Any]:
    with summary_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def reconstruct_node_series(
    trace_path: Path,
    node_stats: Dict[str, Any],
    horizon: float,
    node_ids: Optional[List[int]] = None,
) -> Dict[int, Tuple[List[float], List[int], List[int]]]:
    """Reconstruct (times, in_queue, in_service) step series for each selected node."""
    selected = set(node_ids) if node_ids else None
    nodes: Dict[int, Dict[str, Any]] = {}
    for nid_str, info in node_stats.items():
        nid = int(nid_str)
        if selected is not None and nid not in selected:
            continue
        cfg = info["config"]
        nodes[nid] = {
            "servers": int(cfg["servers"]),
            "capacity": cfg.get("capacity"),
            "in_queue": 0,
            "in_service": 0,
            "times": [0.0],
            "queue_series": [0],
            "svc_series": [0],
        }

    with trace_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            ev = json.loads(line)
            etype = ev["event_type"]
            t = float(ev["timestamp"])

            if etype == "ARRIVAL":
                nid = int(ev["receiver_id"])
                if nid not in nodes:
                    continue
                st = nodes[nid]
                cap = st["capacity"]
                if cap is None or cap == "inf" or (st["in_service"] + st["in_queue"]) < int(cap):
                    if st["in_service"] < st["servers"]:
                        st["in_service"] += 1
                    else:
                        st["in_queue"] += 1
                st["times"].append(t)
                st["queue_series"].append(st["in_queue"])
                st["svc_series"].append(st["in_service"])

            elif etype == "END_SERVICE":
                nid = int(ev["sender_id"])
                if nid not in nodes:
                    continue
                st = nodes[nid]
                if st["in_queue"] > 0:
                    st["in_queue"] -= 1
                elif st["in_service"] > 0:
                    st["in_service"] -= 1
                st["times"].append(t)
                st["queue_series"].append(st["in_queue"])
                st["svc_series"].append(st["in_service"])

    result: Dict[int, Tuple[List[float], List[int], List[int]]] = {}
    for nid, st in nodes.items():
        if st["times"][-1] < horizon:
            st["times"].append(horizon)
            st["queue_series"].append(st["in_queue"])
            st["svc_series"].append(st["in_service"])
        result[nid] = (st["times"], st["queue_series"], st["svc_series"])
    return result


def plot_queue_and_service(
    run_dir: Path,
    node_ids: Optional[List[int]] = None,
    out_dir: Optional[Path] = None,
    show: bool = False,
) -> List[Path]:
    """Generate per-node PNG charts of jobs in queue, in service, and total in station over time."""
    trace_path = Path(run_dir) / "trace.jsonl"
    summary_path = Path(run_dir) / "summary.json"
    if not trace_path.exists():
        raise FileNotFoundError(
            f"Missing '{trace_path}'. Re-run simulation with record_trace=True."
        )
    if not summary_path.exists():
        raise FileNotFoundError(f"Missing '{summary_path}'.")

    summary = load_summary(summary_path)
    horizon = float(summary.get("run", {}).get("horizon", 0.0))
    node_stats: Dict[str, Any] = summary.get("node_stats", {})

    series = reconstruct_node_series(trace_path, node_stats, horizon, node_ids=node_ids)
    if not series:
        raise ValueError(f"No matching nodes found in {summary_path}.")

    plots_dir = Path(out_dir) if out_dir else Path(run_dir) / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: List[Path] = []
    for nid in sorted(series.keys()):
        times, queue, svc = series[nid]
        total = [q + s for q, s in zip(queue, svc)]
        info = node_stats[str(nid)]
        name = info.get("name", f"Node_{nid}")
        cfg = info["config"]
        servers = cfg["servers"]
        cap = cfg.get("capacity", "inf")
        mean_q = info.get("mean_queue_length", 0.0)
        mean_busy = info.get("mean_busy_servers", 0.0)
        mean_occ = info.get("mean_occupancy", 0.0)
        util = info.get("utilization", 0.0)

        print(
            f"Node {nid} ({name}): "
            f"end_queue={queue[-1]} (summary={info.get('in_queue_at_end')}), "
            f"end_svc={svc[-1]} (summary={info.get('in_service_at_end')}), "
            f"end_total={total[-1]}"
        )

        fig, axes = plt.subplots(1, 3, figsize=(5.2 * 3, 4.2), squeeze=False)
        fig.suptitle(
            f"Node {nid} ({name}) — Jobs Over Time (servers={servers}, capacity={cap}, util={util:.3f})",
            fontsize=13,
            fontweight="bold",
        )

        panels = [
            (queue, f"In Queue (Max={max(queue)})", mean_q),
            (svc, f"In Service (Max={max(svc)})", mean_busy),
            (total, f"Total in Station: Queue + Service (Max={max(total)})", mean_occ),
        ]

        for col, (values, title, mean_val) in enumerate(panels):
            ax = axes[0, col]
            ax.step(times, values, where="post", linewidth=1.3, color="steelblue")
            ax.axhline(
                mean_val,
                color="red",
                linestyle="--",
                linewidth=1.2,
                label=f"Mean={mean_val:.4f}",
            )
            ax.set_title(title)
            ax.set_xlabel("Time (s)")
            ax.set_ylabel("Number of Jobs")
            ax.legend(loc="upper right", fontsize=8)
            ax.grid(alpha=0.25)

        fig.tight_layout(rect=(0, 0, 1, 0.92))
        out_file = plots_dir / f"node_{nid}_queue_service.png"
        fig.savefig(out_file, dpi=140)
        if show:
            matplotlib.use("TkAgg", force=False)
            plt.show()
        plt.close(fig)
        saved_paths.append(out_file)

    return saved_paths


# Backward-compatible alias
plot_buffer_and_service = plot_queue_and_service


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint: python -m edge_gateway.plot_trace <run_dir> [--nodes 1 2] [-o out_dir]."""
    parser = argparse.ArgumentParser(
        description="Plot per-node jobs in queue, in service, and total in station over time."
    )
    parser.add_argument(
        "run_dir",
        type=Path,
        help="Simulation output directory containing trace.jsonl and summary.json.",
    )
    parser.add_argument(
        "--nodes",
        type=int,
        nargs="*",
        default=None,
        help="Node IDs to plot (default: all).",
    )
    parser.add_argument(
        "-o",
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for PNG plots (default: <run_dir>/plots).",
    )
    parser.add_argument("--show", action="store_true", help="Display plots interactively.")
    args = parser.parse_args(argv)

    paths = plot_queue_and_service(
        run_dir=args.run_dir,
        node_ids=args.nodes,
        out_dir=args.out_dir,
        show=args.show,
    )
    for p in paths:
        print(f"Saved plot: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
