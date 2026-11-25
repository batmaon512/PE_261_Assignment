"""Simulation runner, atomic output writer, and CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bkitevsim.core import Simulation, SimulationOptions

from .config_loader import ConfigValidationError, load_config
from .lps.base import AbstractProcessLP, AbstractSourceLP, SimulationTracker, SinkLP
from .lps.gateway import (
    BuzzerLP,
    CloudSyncLP,
    CommandSourceLP,
    EdgeAILP,
    GatewaySinkLP,
    LoRaReceiverLP,
    SensorSourceLP,
    StorageLP,
    ValveControllerLP,
)
from .models import Job, SimulationConfig
from .rng import StreamManager


def compute_safe_bucket_width(horizon: float, num_buckets: int = 1024) -> float:
    """Choose LadderQueue bucket_width so bucket_width * num_buckets > horizon."""
    return max(1.0, math.ceil((horizon * 1.25) / float(num_buckets)))


def write_json_atomic(path: Path, payload: Dict[str, Any]) -> None:
    """Atomically write a JSON object to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


def write_jsonl_atomic(path: Path, records: Iterable[Dict[str, Any]]) -> None:
    """Atomically write JSON Lines records to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec) + "\n")
    tmp.replace(path)


def _job_to_dict(job: Job) -> Dict[str, Any]:
    return {
        "job_id": job.job_id,
        "visit_id": job.visit_id,
        "job_type": job.job_type,
        "flow_class": job.flow_class,
        "markov_state": job.markov_state,
        "ai_decision": job.ai_decision,
        "action_status": job.action_status,
        "lifecycle_state": job.lifecycle_state,
        "t_arr": job.t_arr,
        "t_react": job.t_react,
        "t_cmd_done_s5": job.t_cmd_done_s5,
        "t_sink": job.t_sink,
        "valve_retries": job.valve_retries,
        "cloud_retries": job.cloud_retries,
        "outcome": job.outcome,
        "outcome_reason": job.outcome_reason,
    }


def _build_link_map(config: SimulationConfig) -> Dict[int, Dict[int, float]]:
    link_map: Dict[int, Dict[int, float]] = {}
    for lk in config.links:
        link_map.setdefault(lk.from_id, {})[lk.to_id] = lk.delay
    return link_map


def run_from_config(
    config: SimulationConfig,
    output_dir: Optional[Path] = None,
    record_trace: Optional[bool] = None,
    write_outputs: bool = True,
    save_node_samples: Optional[bool] = None,
    scheduled_arrivals_by_source: Optional[Dict[int, List[Tuple[float, Optional[float]]]]] = None,
) -> Dict[str, Any]:
    """Execute a validated SimulationConfig on BkiTevSim."""
    out_path = Path(output_dir or config.run.output_dir)
    keep_samples = config.run.save_node_samples if save_node_samples is None else save_node_samples
    keep_trace = config.run.record_trace if record_trace is None else record_trace
    bucket_width = compute_safe_bucket_width(config.run.horizon)
    options = SimulationOptions(
        end_time=config.run.horizon,
        dispatcher="coroutine",
        bucket_width=bucket_width,
    )
    sim = Simulation(options=options)
    rng = StreamManager(master_seed=config.run.seed, replication=config.run.replication)
    tracker = SimulationTracker(record_trace=keep_trace, record_jobs=True)
    link_map = _build_link_map(config)

    source_lps: List[AbstractSourceLP] = []
    process_lps: List[AbstractProcessLP] = []

    if config.mode == "matrix":
        for src_cfg in config.sources:
            sched = (
                scheduled_arrivals_by_source.get(src_cfg.id)
                if scheduled_arrivals_by_source
                else None
            )
            src_lp = AbstractSourceLP(
                config=src_cfg,
                horizon=config.run.horizon,
                rng=rng,
                tracker=tracker,
                scheduled_arrivals=sched,
            )
            sim.lps[src_lp.lp_id] = src_lp
            source_lps.append(src_lp)

        for node_cfg in config.nodes:
            proc_lp = AbstractProcessLP(
                config=node_cfg,
                rng=rng,
                tracker=tracker,
                routing_row=(config.routing or {}).get(node_cfg.id, {}),
                link_delays=link_map.get(node_cfg.id, {}),
                save_samples=keep_samples,
            )
            sim.lps[proc_lp.lp_id] = proc_lp
            process_lps.append(proc_lp)

        sink_lp = SinkLP(config=config.sink, tracker=tracker)
        sim.lps[sink_lp.lp_id] = sink_lp
    else:
        gw = config.gateway
        if gw is None:
            raise ConfigValidationError("Gateway mode requires 'gateway' configuration")

        inv_station = {lp_id: name for name, lp_id in gw.station_map.items()}
        for req_name in ("S1", "S2", "S3", "S4", "S5", "S6"):
            if req_name not in gw.station_map:
                raise ConfigValidationError(f"gateway.station_map missing '{req_name}'")

        for src_cfg in config.sources:
            sched = (
                scheduled_arrivals_by_source.get(src_cfg.id)
                if scheduled_arrivals_by_source
                else None
            )
            src_cls = CommandSourceLP if src_cfg.job_type == "CMD" else SensorSourceLP
            src_lp = src_cls(
                config=src_cfg,
                horizon=config.run.horizon,
                rng=rng,
                tracker=tracker,
                scheduled_arrivals=sched,
            )
            sim.lps[src_lp.lp_id] = src_lp
            source_lps.append(src_lp)

        station_cls_map = {
            "S1": LoRaReceiverLP,
            "S2": EdgeAILP,
            "S3": StorageLP,
            "S4": BuzzerLP,
            "S5": ValveControllerLP,
        }
        for node_cfg in config.nodes:
            station_name = inv_station.get(node_cfg.id)
            if station_name == "S6":
                proc_lp: AbstractProcessLP = CloudSyncLP(
                    config=node_cfg,
                    gw=gw,
                    sink_id=config.sink.id,
                    rng=rng,
                    tracker=tracker,
                    link_delays=link_map.get(node_cfg.id, {}),
                    save_samples=keep_samples,
                )
            elif station_name in station_cls_map:
                proc_lp = station_cls_map[station_name](
                    config=node_cfg,
                    gw=gw,
                    rng=rng,
                    tracker=tracker,
                    link_delays=link_map.get(node_cfg.id, {}),
                    save_samples=keep_samples,
                )
            else:
                raise ConfigValidationError(
                    f"Node {node_cfg.id} is not mapped to S1..S6 in gateway.station_map"
                )
            sim.lps[proc_lp.lp_id] = proc_lp
            process_lps.append(proc_lp)

        sink_lp = GatewaySinkLP(config=config.sink, gw=gw, tracker=tracker)
        sim.lps[sink_lp.lp_id] = sink_lp

    sim_stats = sim.run()

    # BkSysCoEventLoop does not invoke finalize(), so call it explicitly on all LPs.
    source_stats = {s.lp_id: s.finalize(config.run.horizon) for s in source_lps}
    node_stats = {p.lp_id: p.finalize(config.run.horizon) for p in process_lps}
    sink_stats = sink_lp.finalize(config.run.horizon)

    n_generated = sum(s.generated_count for s in source_lps)
    n_waiting = sum(len(p.queue) for p in process_lps)
    n_in_service = sum(len(p.in_service) for p in process_lps)
    n_terminal = sum(1 for j in tracker.jobs if j.lifecycle_state == "TERMINAL")
    n_in_transit = sum(1 for j in tracker.jobs if j.lifecycle_state == "TRANSIT")
    conservation_ok = n_generated == (n_terminal + n_waiting + n_in_service + n_in_transit)

    summary = {
        "status": "ok",
        "mode": config.mode,
        "run": asdict(config.run),
        "bucket_width": bucket_width,
        "dispatcher_stats": sim_stats,
        "source_stats": source_stats,
        "node_stats": node_stats,
        "sink_stats": sink_stats,
        "verification": {
            "causality_ok": tracker.causality_ok,
            "conservation_ok": conservation_ok,
            "state_invariants_ok": all(p.state_invariants_ok for p in process_lps),
            "n_generated": n_generated,
            "n_terminal": n_terminal,
            "n_waiting": n_waiting,
            "n_in_service": n_in_service,
            "n_in_transit": n_in_transit,
        },
    }

    if write_outputs:
        write_json_atomic(out_path / "summary.json", summary)
        write_jsonl_atomic(out_path / "jobs.jsonl", (_job_to_dict(j) for j in tracker.jobs))
        write_jsonl_atomic(out_path / "trace.jsonl", tracker.trace)
        if keep_samples:
            node_samples = {str(p.lp_id): p.get_samples_dict() for p in process_lps}
            write_json_atomic(out_path / "node_samples.json", node_samples)

    return summary


def run_config_file(
    config_path: Path,
    output_dir: Optional[Path] = None,
    record_trace: Optional[bool] = None,
    save_node_samples: Optional[bool] = None,
) -> Dict[str, Any]:
    """Load, validate, and run a JSON config file; write invalid summary on error."""
    try:
        config = load_config(config_path)
    except ConfigValidationError as exc:
        out_path = Path(output_dir or "output")
        summary = {"status": "invalid", "error": str(exc), "config_path": str(config_path)}
        write_json_atomic(out_path / "summary.json", summary)
        return summary
    return run_from_config(
        config,
        output_dir=output_dir,
        record_trace=record_trace,
        save_node_samples=save_node_samples,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint: python -m edge_gateway.runner <config.json> [-o <out_dir>] [--trace] [--no-node-samples]."""
    parser = argparse.ArgumentParser(description="Run Edge AI Gateway DES Simulation.")
    parser.add_argument("config", type=Path, help="Path to JSON config file.")
    parser.add_argument("-o", "--output-dir", type=Path, default=None, help="Output directory override.")
    parser.add_argument("--trace", action="store_true", help="Record full event trace into trace.jsonl.")
    parser.add_argument(
        "--no-node-samples",
        action="store_true",
        help="Disable per-job node sample lists (use O(1) RunningStats instead).",
    )
    args = parser.parse_args(argv)

    summary = run_config_file(
        args.config,
        output_dir=args.output_dir,
        record_trace=True if args.trace else None,
        save_node_samples=False if args.no_node_samples else None,
    )
    if summary.get("status") != "ok":
        print(f"INVALID CONFIG: {summary.get('error')}", file=sys.stderr)
        return 1
    print(f"Simulation finished: status={summary['status']}, mode={summary['mode']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
