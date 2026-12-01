"""Data models and configuration schemas for the Queuing Network & Gateway Simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union


@dataclass
class Job:
    """Represents a single circulating job/workflow in the queuing network."""

    job_id: int
    t_arr: float
    visit_id: int = 0
    job_type: str = "SENSOR"  # "SENSOR" or "CMD"
    flow_class: str = "LOG_UPLINK"  # "LOG_UPLINK" or "CMD_DOWNLINK"

    # Workload regime at creation (used by MMPP-2)
    markov_state: int = 0
    branch_profile: Optional[Tuple[float, float, float]] = None

    # Journey state across Gateway stations
    ai_decision: str = "NONE"  # "NONE", "NORMAL", "ALERT", "INTERVENTION"
    action_status: str = "PENDING"  # "PENDING", "INTERVENED", "ESCALATED", "ALERTED", "DROPPED", "CANCELLED"
    valve_retries: Optional[int] = None
    valve_start_time: Optional[float] = None
    cloud_retries: Optional[int] = None
    cloud_start_time: Optional[float] = None

    # Lifecycle & outcome timestamps
    lifecycle_state: str = "TRANSIT"  # "TRANSIT", "WAITING", "SERVICE", "TERMINAL"
    t_react: Optional[float] = None
    t_cmd_done_s5: Optional[float] = None
    t_sink: Optional[float] = None
    outcome: Optional[str] = None
    outcome_reason: Optional[str] = None

    def next_visit(self) -> int:
        """Increment and return the monotonic visit counter."""
        self.visit_id += 1
        return self.visit_id


@dataclass
class MarkovPatternConfig:
    """Two-state (or multi-state) MMPP workload pattern configuration."""

    rates: List[float]
    transition_matrix: List[List[float]]
    initial_state: int = 0
    branch_profiles: Optional[List[Tuple[float, float, float]]] = None


@dataclass
class DecisionChainConfig:
    """3-state DTMC transition matrix over (NORMAL, ALERT, INTERVENTION) per job."""

    transition_matrix: List[List[float]]
    initial_decision: str = "NORMAL"


@dataclass
class SourceConfig:
    """Configuration for a Source LP."""

    id: int
    rate: Union[float, List[float]]
    distribution: str = "exponential"  # "exponential" or "mmpp2"
    calling_population: float = float("inf")
    max_jobs: Optional[int] = None
    entry_node_id: int = 1
    job_type: str = "SENSOR"
    flow_class: str = "LOG_UPLINK"
    markov_pattern: Optional[MarkovPatternConfig] = None
    decision_chain: Optional[DecisionChainConfig] = None
    scenario_config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class NodeConfig:
    """Configuration for a Process Node (A/S/c/B) LP."""

    id: int
    name: str
    mu: float
    service_dist: str = "exponential"  # "exponential" or "deterministic"
    servers: float = 1.0  # int >= 1 or inf
    capacity: float = float("inf")  # int >= servers or inf
    discipline: str = "FIFO"  # "FIFO", "LIFO", "priority"
    overflow_policy: str = "DROP"  # "DROP" or "OVERWRITE"


@dataclass
class LinkConfig:
    """Directed link between two LPs with optional propagation delay."""

    from_id: int
    to_id: int
    delay: float = 0.0


@dataclass
class GatewayConfig:
    """Gateway-specific routing probabilities, retry limits, and SLA deadlines."""

    p23: float
    p24: float
    p25: float
    p_err: float
    p55: float
    p54: float
    p53: float
    p66: float
    lambda_cmd: float
    r_v: int
    T_v: float
    r_c: int
    T_c: float
    D_react: float
    D_total: float
    station_map: Dict[str, int] = field(default_factory=dict)


@dataclass
class SinkConfig:
    """Configuration for the Sink LP."""

    id: int
    export_filters: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RunConfig:
    """Simulation horizon, PRNG seed, replication index, and output settings."""

    horizon: float
    seed: int
    replication: int = 0
    output_dir: str = "output"
    save_node_samples: bool = True
    record_trace: bool = False


@dataclass
class SimulationConfig:
    """Top-level validated simulation configuration."""

    mode: str  # "matrix" or "gateway"
    sources: List[SourceConfig]
    nodes: List[NodeConfig]
    links: List[LinkConfig]
    sink: SinkConfig
    run: RunConfig
    routing: Optional[Dict[int, Dict[int, float]]] = None
    gateway: Optional[GatewayConfig] = None
    raw_config: Dict[str, Any] = field(default_factory=dict)
