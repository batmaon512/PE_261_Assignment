"""JSON configuration loader and strict validator."""

from __future__ import annotations

import json
import math
import secrets
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from .models import (
    DecisionChainConfig,
    GatewayConfig,
    LinkConfig,
    MarkovPatternConfig,
    NodeConfig,
    RunConfig,
    SimulationConfig,
    SinkConfig,
    SourceConfig,
)

_MAX_UINT64 = (1 << 64) - 1
_PROB_TOL = 1e-12


class ConfigValidationError(ValueError):
    """Raised when simulation JSON configuration violates schema or constraints."""


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _req_int(v: Any, name: str, min_val: int = 0) -> int:
    if not _is_int(v) or v < min_val:
        raise ConfigValidationError(f"'{name}' must be int >= {min_val}, got {v!r}")
    return v


def _req_float(v: Any, name: str, gt_zero: bool = False) -> float:
    if not _is_num(v) or (float(v) <= 0.0 if gt_zero else float(v) < 0.0):
        op = ">" if gt_zero else ">="
        raise ConfigValidationError(f"'{name}' must be finite number {op} 0, got {v!r}")
    return float(v)


def _req_prob(v: Any, name: str) -> float:
    p = _req_float(v, name, gt_zero=False)
    if p > 1.0:
        raise ConfigValidationError(f"'{name}' must be in [0, 1], got {p}")
    return p


def _req_cap_or_inf(v: Any, name: str) -> float:
    if v == "inf" or v == float("inf"):
        return float("inf")
    return float(_req_int(v, name, min_val=1))


def _req_enum(v: Any, allowed: Tuple[str, ...], name: str) -> str:
    if v not in allowed:
        raise ConfigValidationError(f"'{name}' must be one of {allowed}, got {v!r}")
    return v


def _parse_markov(raw: Dict[str, Any], idx: int) -> MarkovPatternConfig:
    rates_raw = raw.get("rates")
    mat_raw = raw.get("transition_matrix")
    if not isinstance(rates_raw, list) or len(rates_raw) < 2:
        raise ConfigValidationError(f"source[{idx}].scenario_config.rates must have >= 2 rates")
    rates = [_req_float(r, f"source[{idx}].rates[{i}]", gt_zero=True) for i, r in enumerate(rates_raw)]
    n = len(rates)

    if not isinstance(mat_raw, list) or len(mat_raw) != n:
        raise ConfigValidationError(f"source[{idx}].transition_matrix must be {n}x{n}")
    matrix: List[List[float]] = []
    for r_i, row in enumerate(mat_raw):
        if not isinstance(row, list) or len(row) != n or any(not _is_num(x) for x in row):
            raise ConfigValidationError(f"transition_matrix[{r_i}] must be {n} numbers")
        vals = [float(x) for x in row]
        if abs(sum(vals)) > _PROB_TOL:
            raise ConfigValidationError(f"Q row {r_i} must sum to 0, got {sum(vals)}")
        if any(vals[c_i] < 0.0 for c_i in range(n) if c_i != r_i):
            raise ConfigValidationError(f"Off-diagonal Q[{r_i}] entries must be >= 0")
        matrix.append(vals)

    init_s = _req_int(raw.get("initial_state", 0), f"source[{idx}].initial_state")
    if init_s >= n:
        raise ConfigValidationError(f"initial_state must be < {n}, got {init_s}")

    profiles_raw = raw.get("branch_profiles")
    profiles: Optional[List[Tuple[float, float, float]]] = None
    if profiles_raw is not None:
        if not isinstance(profiles_raw, list) or len(profiles_raw) != n:
            raise ConfigValidationError(f"branch_profiles must have {n} items")
        profiles = []
        for s_i, p in enumerate(profiles_raw):
            if not isinstance(p, list) or len(p) != 3:
                raise ConfigValidationError(f"branch_profiles[{s_i}] must have 3 values")
            vals = tuple(_req_prob(p[k], f"branch_profiles[{s_i}][{k}]") for k in range(3))
            if abs(sum(vals) - 1.0) > _PROB_TOL:
                raise ConfigValidationError(f"branch_profiles[{s_i}] must sum to 1.0")
            profiles.append(vals)  # type: ignore[arg-type]

    return MarkovPatternConfig(rates=rates, transition_matrix=matrix, initial_state=init_s, branch_profiles=profiles)


def _parse_decision_chain(sc_cfg: Dict[str, Any], idx: int) -> DecisionChainConfig:
    mat_raw = sc_cfg.get("decision_matrix")
    if not isinstance(mat_raw, list) or len(mat_raw) != 3:
        raise ConfigValidationError(f"source[{idx}].scenario_config.decision_matrix must be 3x3")
    matrix: List[List[float]] = []
    for r_i, row in enumerate(mat_raw):
        if not isinstance(row, list) or len(row) != 3:
            raise ConfigValidationError(f"decision_matrix[{r_i}] must have length 3")
        vals = [_req_prob(row[c_i], f"decision_matrix[{r_i}][{c_i}]") for c_i in range(3)]
        if abs(sum(vals) - 1.0) > _PROB_TOL:
            raise ConfigValidationError(f"decision_matrix[{r_i}] must sum to 1.0, got {sum(vals)}")
        matrix.append(vals)

    init_dec = _req_enum(
        sc_cfg.get("initial_decision", "NORMAL"),
        ("NORMAL", "ALERT", "INTERVENTION"),
        f"source[{idx}].scenario_config.initial_decision",
    )
    return DecisionChainConfig(transition_matrix=matrix, initial_decision=init_dec)


def _parse_sources(data: Dict[str, Any]) -> List[SourceConfig]:
    raw = data.get("sources", data.get("source"))
    raw_list = [raw] if isinstance(raw, dict) else raw
    if not isinstance(raw_list, list) or not raw_list:
        raise ConfigValidationError("Missing or invalid 'source'/'sources' section")

    out: List[SourceConfig] = []
    for idx, src in enumerate(raw_list):
        if not isinstance(src, dict):
            raise ConfigValidationError(f"source[{idx}] must be an object")
        dist = _req_enum(src.get("distribution", "exponential"), ("exponential", "mmpp2"), f"source[{idx}].distribution")
        rate_raw = src.get("rate")
        rate: Union[float, List[float]]
        if dist == "exponential":
            rate = _req_float(rate_raw, f"source[{idx}].rate", gt_zero=True)
        elif isinstance(rate_raw, list):
            rate = [_req_float(r, f"source[{idx}].rate[{i}]", gt_zero=True) for i, r in enumerate(rate_raw)]
        else:
            rate = _req_float(rate_raw, f"source[{idx}].rate", gt_zero=True)

        max_jobs_raw = src.get("max_jobs")
        max_jobs = _req_int(max_jobs_raw, f"source[{idx}].max_jobs", min_val=1) if max_jobs_raw is not None else None
        job_type = _req_enum(src.get("job_type", "SENSOR"), ("SENSOR", "CMD"), f"source[{idx}].job_type")
        default_fc = "LOG_UPLINK" if job_type == "SENSOR" else "CMD_DOWNLINK"
        flow_class = _req_enum(src.get("flow_class", default_fc), ("LOG_UPLINK", "CMD_DOWNLINK"), f"source[{idx}].flow_class")

        sc_cfg = src.get("scenario_config") or {}
        if not isinstance(sc_cfg, dict):
            raise ConfigValidationError(f"source[{idx}].scenario_config must be an object")
        markov = None
        if dist == "mmpp2":
            if "transition_matrix" not in sc_cfg:
                raise ConfigValidationError(f"source[{idx}] with 'mmpp2' requires scenario_config.transition_matrix")
            mp_dict = sc_cfg if "rates" in sc_cfg or not isinstance(rate, list) else {**sc_cfg, "rates": rate}
            markov = _parse_markov(mp_dict, idx)

        decision_chain = _parse_decision_chain(sc_cfg, idx) if "decision_matrix" in sc_cfg else None

        out.append(
            SourceConfig(
                id=_req_int(src.get("id"), f"source[{idx}].id"),
                rate=rate,
                distribution=dist,
                calling_population=_req_cap_or_inf(src.get("calling_population", "inf"), f"source[{idx}].calling_population"),
                max_jobs=max_jobs,
                entry_node_id=_req_int(src.get("entry_node_id", 1), f"source[{idx}].entry_node_id"),
                job_type=job_type,
                flow_class=flow_class,
                markov_pattern=markov,
                decision_chain=decision_chain,
                scenario_config=sc_cfg,
            )
        )
    return out


def _parse_nodes(data: Dict[str, Any]) -> List[NodeConfig]:
    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ConfigValidationError("'nodes' must be a non-empty list")

    out: List[NodeConfig] = []
    for idx, n in enumerate(raw_nodes):
        if not isinstance(n, dict):
            raise ConfigValidationError(f"nodes[{idx}] must be an object")
        nid = _req_int(n.get("id"), f"nodes[{idx}].id")
        servers = _req_cap_or_inf(n.get("servers", 1), f"nodes[{idx}].servers")
        capacity = _req_cap_or_inf(n.get("capacity", "inf"), f"nodes[{idx}].capacity")
        if math.isinf(servers) and not math.isinf(capacity):
            raise ConfigValidationError(f"nodes[{idx}] with infinite servers must have capacity='inf'")
        if capacity < servers:
            raise ConfigValidationError(f"nodes[{idx}].capacity ({capacity}) < servers ({servers})")

        out.append(
            NodeConfig(
                id=nid,
                name=str(n.get("name", f"S{nid}")),
                mu=_req_float(n.get("mu"), f"nodes[{idx}].mu", gt_zero=True),
                service_dist=_req_enum(n.get("service_dist", "exponential"), ("exponential", "deterministic"), f"nodes[{idx}].service_dist"),
                servers=servers,
                capacity=capacity,
                discipline=_req_enum(n.get("discipline", "FIFO"), ("FIFO", "LIFO", "priority"), f"nodes[{idx}].discipline"),
                overflow_policy=_req_enum(n.get("overflow_policy", "DROP"), ("DROP", "OVERWRITE"), f"nodes[{idx}].overflow_policy"),
            )
        )
    return out


def _parse_routing(data: Dict[str, Any], valid_ids: set[int]) -> Dict[int, Dict[int, float]]:
    raw = data.get("routing")
    if not isinstance(raw, dict) or not raw:
        raise ConfigValidationError("Matrix mode requires non-empty 'routing' map")
    routing: Dict[int, Dict[int, float]] = {}
    for sk, targets in raw.items():
        sid = _req_int(int(sk) if str(sk).isdigit() else sk, "routing.source_id")
        if sid not in valid_ids or not isinstance(targets, dict) or not targets:
            raise ConfigValidationError(f"Invalid routing entry for node {sk!r}")
        row: Dict[int, float] = {}
        for dk, pv in targets.items():
            did = _req_int(int(dk) if str(dk).isdigit() else dk, f"routing[{sid}].target_id")
            if did not in valid_ids:
                raise ConfigValidationError(f"Routing target {did} not found")
            row[did] = _req_prob(pv, f"routing[{sid}][{did}]")
        if abs(sum(row.values()) - 1.0) > _PROB_TOL:
            raise ConfigValidationError(f"Routing row {sid} must sum to 1.0, got {sum(row.values())}")
        routing[sid] = row
    return routing


def _parse_gateway(data: Dict[str, Any]) -> GatewayConfig:
    gw = data.get("gateway")
    if not isinstance(gw, dict):
        raise ConfigValidationError("Gateway mode requires 'gateway' object")
    p23, p24, p25 = (_req_prob(gw.get(k), f"gateway.{k}") for k in ("p23", "p24", "p25"))
    if abs((p23 + p24 + p25) - 1.0) > _PROB_TOL:
        raise ConfigValidationError("gateway p23 + p24 + p25 must equal 1.0")
    p55, p54, p53 = (_req_prob(gw.get(k), f"gateway.{k}") for k in ("p55", "p54", "p53"))
    if abs((p55 + p54 + p53) - 1.0) > _PROB_TOL or p55 >= 1.0:
        raise ConfigValidationError("gateway p55 + p54 + p53 must equal 1.0 and p55 < 1.0")
    p66 = _req_prob(gw.get("p66"), "gateway.p66")
    if p66 >= 1.0:
        raise ConfigValidationError("gateway.p66 must be < 1.0")

    smap_raw = gw.get("station_map", {"S1": 1, "S2": 2, "S3": 3, "S4": 4, "S5": 5, "S6": 6})
    if not isinstance(smap_raw, dict):
        raise ConfigValidationError("gateway.station_map must be an object")

    return GatewayConfig(
        p23=p23, p24=p24, p25=p25,
        p_err=_req_prob(gw.get("p_err"), "gateway.p_err"),
        p55=p55, p54=p54, p53=p53,
        p66=p66,
        lambda_cmd=_req_float(gw.get("lambda_cmd", 0.0), "gateway.lambda_cmd"),
        r_v=_req_int(gw.get("r_v"), "gateway.r_v"),
        T_v=_req_float(gw.get("T_v"), "gateway.T_v", gt_zero=True),
        r_c=_req_int(gw.get("r_c"), "gateway.r_c"),
        T_c=_req_float(gw.get("T_c"), "gateway.T_c", gt_zero=True),
        D_react=_req_float(gw.get("D_react"), "gateway.D_react", gt_zero=True),
        D_total=_req_float(gw.get("D_total"), "gateway.D_total", gt_zero=True),
        station_map={str(k): _req_int(v, f"gateway.station_map.{k}") for k, v in smap_raw.items()},
    )


def validate_config_dict(data: Dict[str, Any]) -> SimulationConfig:
    """Validate a raw dictionary and build a SimulationConfig object."""
    if not isinstance(data, dict):
        raise ConfigValidationError("Top-level configuration must be a JSON object")

    sources = _parse_sources(data)
    nodes = _parse_nodes(data)
    raw_sink = data.get("sink")
    if not isinstance(raw_sink, dict):
        raise ConfigValidationError("Missing required 'sink' object")
    sink = SinkConfig(id=_req_int(raw_sink.get("id"), "sink.id"), export_filters=raw_sink.get("export_filters", {}))

    all_ids = [s.id for s in sources] + [n.id for n in nodes] + [sink.id]
    if len(set(all_ids)) != len(all_ids):
        raise ConfigValidationError(f"Duplicate LP IDs across sources/nodes/sink: {all_ids}")
    valid_ids = set(all_ids)

    for src in sources:
        if src.entry_node_id not in valid_ids:
            raise ConfigValidationError(f"Source {src.id} entry_node_id={src.entry_node_id} not found")

    raw_links = data.get("links", [])
    if not isinstance(raw_links, list):
        raise ConfigValidationError("'links' must be a list")
    links = []
    for i, lk in enumerate(raw_links):
        if not isinstance(lk, dict):
            raise ConfigValidationError(f"links[{i}] must be an object")
        f_id = _req_int(lk.get("from"), f"links[{i}].from")
        t_id = _req_int(lk.get("to"), f"links[{i}].to")
        if f_id not in valid_ids or t_id not in valid_ids:
            raise ConfigValidationError(f"links[{i}] references unknown LP ID ({f_id} -> {t_id})")
        links.append(LinkConfig(from_id=f_id, to_id=t_id, delay=_req_float(lk.get("delay", 0.0), f"links[{i}].delay")))

    raw_run = data.get("run")
    if not isinstance(raw_run, dict):
        raise ConfigValidationError("Missing required 'run' object")
    seed_raw = raw_run.get("seed")
    if seed_raw is None:
        seed = secrets.randbits(64)
    elif _is_int(seed_raw) and 0 <= seed_raw <= _MAX_UINT64:
        seed = seed_raw
    else:
        raise ConfigValidationError(f"run.seed must be in [0, 2^64-1] or null, got {seed_raw!r}")

    save_samples_raw = raw_run.get("save_node_samples", True)
    if not isinstance(save_samples_raw, bool):
        raise ConfigValidationError(
            f"'run.save_node_samples' must be a boolean, got {save_samples_raw!r}"
        )
    record_trace_raw = raw_run.get("record_trace", False)
    if not isinstance(record_trace_raw, bool):
        raise ConfigValidationError(
            f"'run.record_trace' must be a boolean, got {record_trace_raw!r}"
        )

    run_cfg = RunConfig(
        horizon=_req_float(raw_run.get("H"), "run.H", gt_zero=True),
        seed=seed,
        replication=_req_int(raw_run.get("replication", 0), "run.replication"),
        output_dir=str(raw_run.get("output_dir", "output")),
        save_node_samples=save_samples_raw,
        record_trace=record_trace_raw,
    )

    mode = _req_enum(data.get("mode", "gateway" if "gateway" in data else "matrix"), ("matrix", "gateway"), "mode")
    routing = _parse_routing(data, valid_ids) if mode == "matrix" else None
    gateway = _parse_gateway(data) if mode == "gateway" else None

    return SimulationConfig(
        mode=mode, sources=sources, nodes=nodes, links=links,
        sink=sink, run=run_cfg, routing=routing, gateway=gateway, raw_config=data,
    )


def load_config(path: Union[str, Path]) -> SimulationConfig:
    """Load and validate a JSON configuration file."""
    file_path = Path(path)
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigValidationError(f"Failed to load JSON '{file_path}': {exc}") from exc
    return validate_config_dict(data)
