"""Phase 0 unit tests: models, SHA-256 StreamManager, JSON validation, and runner."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

_APP_ROOT = Path(__file__).resolve().parents[1]
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from edge_gateway.config_loader import ConfigValidationError, load_config, validate_config_dict
from edge_gateway.models import Job
from edge_gateway.rng import StreamManager, derive_uint64_seed
from edge_gateway.runner import compute_safe_bucket_width, main as runner_main, run_config_file


class TestPhase0(unittest.TestCase):
    def test_job_schema_defaults_and_visit(self) -> None:
        job = Job(job_id=1, t_arr=0.5)
        self.assertEqual(job.job_type, "SENSOR")
        self.assertEqual(job.flow_class, "LOG_UPLINK")
        self.assertIsNone(job.valve_retries)
        self.assertIsNone(job.cloud_retries)
        self.assertEqual(job.next_visit(), 1)
        self.assertEqual(job.next_visit(), 2)

    def test_rng_determinism_and_stream_isolation(self) -> None:
        s1 = derive_uint64_seed(42, 0, "service-1")
        s2 = derive_uint64_seed(42, 0, "service-2")
        self.assertNotEqual(s1, s2)
        self.assertEqual(s1, derive_uint64_seed(42, 0, "service-1"))

        mgr_a = StreamManager(master_seed=42, replication=0)
        mgr_b = StreamManager(master_seed=42, replication=0)
        self.assertEqual(
            [mgr_a.expovariate("source-arrival", 5.0) for _ in range(5)],
            [mgr_b.expovariate("source-arrival", 5.0) for _ in range(5)],
        )

    @staticmethod
    def _sample_mm1_dict() -> dict:
        return {
            "mode": "matrix",
            "source": {"id": 0, "rate": 4.0, "distribution": "exponential", "entry_node_id": 1},
            "nodes": [{"id": 1, "name": "MM1", "mu": 5.0, "servers": 1, "capacity": "inf"}],
            "links": [],
            "routing": {"1": {"2": 1.0}},
            "sink": {"id": 2},
            "run": {"H": 50.0, "seed": 42, "replication": 0, "output_dir": "output/mm1_test"},
        }

    def test_load_sample_configs(self) -> None:
        mm1_cfg = validate_config_dict(self._sample_mm1_dict())
        self.assertEqual(mm1_cfg.mode, "matrix")
        self.assertEqual(len(mm1_cfg.sources), 1)

        gw_cfg = load_config(_APP_ROOT / "configs" / "sample_config.json")
        self.assertEqual(gw_cfg.mode, "gateway")
        self.assertEqual(len(gw_cfg.sources), 2)
        self.assertEqual(len(gw_cfg.nodes), 6)

    def test_invalid_configs_rejected(self) -> None:
        valid = self._sample_mm1_dict()

        bad_routing = json.loads(json.dumps(valid))
        bad_routing["routing"]["1"]["2"] = 0.9
        with self.assertRaises(ConfigValidationError):
            validate_config_dict(bad_routing)

        bad_cap = json.loads(json.dumps(valid))
        bad_cap["nodes"][0]["servers"] = 4
        bad_cap["nodes"][0]["capacity"] = 2
        with self.assertRaises(ConfigValidationError):
            validate_config_dict(bad_cap)

        bad_mu = json.loads(json.dumps(valid))
        bad_mu["nodes"][0]["mu"] = -1.0
        with self.assertRaises(ConfigValidationError):
            validate_config_dict(bad_mu)

    def test_decision_chain_dtmc_validation(self) -> None:
        gw = json.loads((_APP_ROOT / "configs" / "sample_config.json").read_text(encoding="utf-8"))
        gw["sources"][0]["scenario_config"] = {
            "initial_decision": "NORMAL",
            "decision_matrix": [
                [0.8, 0.15, 0.05],
                [0.3, 0.5, 0.2],
                [0.1, 0.3, 0.6],
            ],
        }
        cfg = validate_config_dict(gw)
        self.assertIsNotNone(cfg.sources[0].decision_chain)
        self.assertEqual(cfg.sources[0].decision_chain.initial_decision, "NORMAL")

        bad_gw = json.loads(json.dumps(gw))
        bad_gw["sources"][0]["scenario_config"]["decision_matrix"][0] = [0.8, 0.1, 0.2]
        with self.assertRaises(ConfigValidationError):
            validate_config_dict(bad_gw)

    def test_safe_bucket_width_prevents_wraparound(self) -> None:
        for h in (5.0, 100.0, 1000.0, 5000.0, 20000.0):
            self.assertGreater(compute_safe_bucket_width(h, num_buckets=1024) * 1024, h)

    def test_runner_and_invalid_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bad_file = tmp_path / "bad.json"
            bad_file.write_text('{"mode": "matrix"}', encoding="utf-8")
            out_dir = tmp_path / "out_bad"

            self.assertEqual(runner_main([str(bad_file), "-o", str(out_dir)]), 1)
            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "invalid")

            ok_file = tmp_path / "ok.json"
            ok_file.write_text(json.dumps(self._sample_mm1_dict()), encoding="utf-8")
            out_ok = tmp_path / "out_ok"
            summary_ok = run_config_file(ok_file, output_dir=out_ok)
            self.assertEqual(summary_ok["status"], "ok")
            self.assertTrue((out_ok / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
