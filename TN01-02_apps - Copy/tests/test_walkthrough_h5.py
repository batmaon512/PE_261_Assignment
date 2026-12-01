"""Standalone Verification test: Deterministic Trace Walkthrough (H=5)."""

from __future__ import annotations

import logging
import sys
import unittest
from pathlib import Path

_APP_ROOT = Path(__file__).resolve().parents[1]
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from edge_gateway.config_loader import validate_config_dict
from edge_gateway.runner import run_from_config

logging.getLogger("bkitevsim").setLevel(logging.ERROR)


class TestWalkthroughH5(unittest.TestCase):
    def test_deterministic_trace_walkthrough_h5(self) -> None:
        raw = {
            "mode": "matrix",
            "source": {
                "id": 0,
                "rate": 1.0,
                "distribution": "exponential",
                "max_jobs": 2,
                "entry_node_id": 1,
            },
            "nodes": [
                {
                    "id": 1,
                    "name": "SingleServer",
                    "mu": 1.0,
                    "service_dist": "exponential",
                    "servers": 1,
                    "capacity": "inf",
                }
            ],
            "links": [],
            "routing": {"1": {"2": 1.0}},
            "sink": {"id": 2},
            "run": {"H": 5.0, "seed": 42, "replication": 0},
        }
        cfg = validate_config_dict(raw)
        summary = run_from_config(
            cfg,
            record_trace=True,
            write_outputs=False,
            scheduled_arrivals_by_source={0: [(1.0, 2.0), (2.0, 1.0)]},
        )
        ver = summary["verification"]
        node = summary["node_stats"][1]
        sink = summary["sink_stats"]

        self.assertTrue(ver["causality_ok"])
        self.assertTrue(ver["conservation_ok"])
        self.assertTrue(ver["state_invariants_ok"])
        self.assertAlmostEqual(node["area_q"], 1.0, places=9)
        self.assertAlmostEqual(node["mean_queue_length"], 0.2, places=9)
        self.assertAlmostEqual(node["area_busy"], 3.0, places=9)
        self.assertAlmostEqual(node["utilization"], 0.6, places=9)
        self.assertEqual(sink["completed_count"], 2)
        self.assertAlmostEqual(sink["mean_sojourn_time"], 2.0, places=9)


if __name__ == "__main__":
    unittest.main()
