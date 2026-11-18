"""Gateway and Queuing Network DES Simulator built on BkiTevSim."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure TN01-02_apps (containing the local bkitevsim copy) takes priority on sys.path
_LOCAL_CORE_ROOT = str(Path(__file__).resolve().parents[1])
if _LOCAL_CORE_ROOT not in sys.path:
    sys.path.insert(0, _LOCAL_CORE_ROOT)

from .models import (  # noqa: E402
    DecisionChainConfig,
    GatewayConfig,
    Job,
    LinkConfig,
    MarkovPatternConfig,
    NodeConfig,
    RunConfig,
    SimulationConfig,
    SinkConfig,
    SourceConfig,
)
from .rng import StreamManager, derive_uint64_seed  # noqa: E402
from .config_loader import ConfigValidationError, load_config, validate_config_dict  # noqa: E402

__all__ = [
    "Job",
    "MarkovPatternConfig",
    "DecisionChainConfig",
    "SourceConfig",
    "NodeConfig",
    "LinkConfig",
    "GatewayConfig",
    "SinkConfig",
    "RunConfig",
    "SimulationConfig",
    "StreamManager",
    "derive_uint64_seed",
    "ConfigValidationError",
    "load_config",
    "validate_config_dict",
]
