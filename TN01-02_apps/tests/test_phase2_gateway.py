"""Phase 2 Verification & Validation tests for IoT Edge AI Gateway mode."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from edge_gateway.config_loader import load_config, validate_config_dict
from edge_gateway.runner import run_config_file, run_from_config


class TestPhase2Gateway(unittest.TestCase):
    def test_nonblocking_flow_balance(self) -> None:
        cfg = load_config(APP_ROOT / "configs" / "sample_config.json")
        # Enforce non-blocking V&V parameters
        cfg.run.horizon = 2000.0
        cfg.run.save_node_samples = False
        cfg.sources[0].rate = 5.0
        assert cfg.gateway is not None
        cfg.gateway.r_v = 1000
        cfg.gateway.T_v = 1000.0
        cfg.gateway.r_c = 1000
        cfg.gateway.T_c = 1000.0
        cfg.run.seed = 42
        summary = run_from_config(cfg, write_outputs=False)
        self.assertEqual(summary["status"], "ok")
        self.assertTrue(summary["verification"]["conservation_ok"])
        self.assertTrue(summary["verification"]["causality_ok"])

        H = cfg.run.horizon
        ns = summary["node_stats"]
        lam1_sim = ns[1]["arrivals"] / H
        lam2_sim = ns[2]["arrivals"] / H
        lam3_sim = ns[3]["arrivals"] / H
        lam4_sim = ns[4]["arrivals"] / H
        lam5_sim = ns[5]["arrivals"] / H
        lam6_sim = ns[6]["arrivals"] / H
        xsink_sim = summary["sink_stats"]["throughput"]

        # Theoretical closed-form non-blocking rates from cfg
        # S5 retries with p55/(p55+p53) and only escalates on retry/timeout overflow
        gw = cfg.gateway
        assert gw is not None
        lam_sensor = float(cfg.sources[0].rate)
        lam_cmd = float(cfg.sources[1].rate) if len(cfg.sources) > 1 else gw.lambda_cmd
        lam1_th = lam_sensor
        lam2_th = (1.0 - gw.p_err) * lam1_th
        p55_norm = gw.p55 / (gw.p55 + gw.p53)
        lam5_th = (gw.p25 * lam2_th + lam_cmd) / (1.0 - p55_norm)
        lam4_th = gw.p24 * lam2_th
        lam3_th = lam2_th + lam_cmd
        lam6_th = (lam2_th + 2.0 * lam_cmd) / (1.0 - gw.p66)
        xsink_th = lam3_th

        for name, sim_val, th_val in [
            ("lambda_1", lam1_sim, lam1_th),
            ("lambda_2", lam2_sim, lam2_th),
            ("lambda_3", lam3_sim, lam3_th),
            ("lambda_4", lam4_sim, lam4_th),
            ("lambda_5", lam5_sim, lam5_th),
            ("lambda_6", lam6_sim, lam6_th),
            ("X_sink", xsink_sim, xsink_th),
        ]:
            rel_err = abs(sim_val - th_val) / th_val
            self.assertLess(
                rel_err,
                0.05,
                f"{name}: sim={sim_val:.4f} vs theory={th_val:.4f} (rel_err={rel_err:.4f})",
            )

    def test_baseline_reproducibility_causality_and_outcomes(self) -> None:
        raw = json.loads((APP_ROOT / "configs" / "sample_config.json").read_text(encoding="utf-8"))
        for node, cap in zip(raw["nodes"], (32, 16, 64, "inf", 8, "inf")):
            node["capacity"] = cap
        raw["run"]["H"] = 200.0
        raw["run"]["record_trace"] = True

        with tempfile.TemporaryDirectory() as tmp:
            out1 = Path(tmp) / "run1"
            out2 = Path(tmp) / "run2"
            cfg1 = validate_config_dict(raw)
            cfg2 = validate_config_dict(raw)

            s1 = run_from_config(cfg1, output_dir=out1, write_outputs=True)
            s2 = run_from_config(cfg2, output_dir=out2, write_outputs=True)

            self.assertTrue(s1["verification"]["conservation_ok"])
            self.assertTrue(s1["verification"]["causality_ok"])

            for fname in ("jobs.jsonl", "trace.jsonl"):
                self.assertEqual(
                    (out1 / fname).read_bytes(),
                    (out2 / fname).read_bytes(),
                    f"{fname} is not byte-identical across identical seed/replication",
                )

            j1 = json.loads((out1 / "summary.json").read_text(encoding="utf-8"))
            j2 = json.loads((out2 / "summary.json").read_text(encoding="utf-8"))
            j1.pop("dispatcher_stats", None)
            j2.pop("dispatcher_stats", None)
            self.assertEqual(j1, j2)

            # Verify O1..O7 partition + unfinished == sensor_total
            sink = s1["sink_stats"]
            o_sum = sum(sink["outcomes"].values()) + sink["sensor_unfinished"]
            self.assertEqual(o_sum, sink["sensor_total"])
            self.assertGreater(sink["cmd_stats"]["total"], 0)
            self.assertGreater(sink["T_loop"]["count"], 0)

            # Verify S5 branch_stats counts and empirical probabilities
            s5_stats = s1["node_stats"][5]
            bstats = s5_stats["branch_stats"]
            self.assertEqual(bstats["total_completed_branches"], s5_stats["completed_services"])
            self.assertAlmostEqual(sum(bstats["empirical_probs"].values()), 1.0, places=9)
            self.assertIn("limit_triggers", bstats)
            lt5 = bstats["limit_triggers"]
            self.assertEqual(
                bstats["counts"]["escalate_S4"],
                lt5["timeout_exceeded"] + lt5["retry_exceeded"] - lt5["both_exceeded"],
            )

            # Verify S6 branch_stats (upstream/downstream + limit_triggers)
            s6_stats = s1["node_stats"][6]
            b6 = s6_stats["branch_stats"]
            self.assertEqual(b6["total_completed_branches"], s6_stats["completed_services"])
            self.assertAlmostEqual(sum(b6["empirical_probs"].values()), 1.0, places=9)
            self.assertEqual(
                b6["by_flow_class"]["upstream"]["total"] + b6["by_flow_class"]["downstream"]["total"],
                b6["total_completed_branches"],
            )
            lt6 = b6["limit_triggers"]
            self.assertEqual(
                b6["counts"]["cancelled"],
                lt6["timeout_exceeded"] + lt6["retry_exceeded"] - lt6["both_exceeded"],
            )

            # Verify causality in trace.jsonl directly
            timestamps = [
                json.loads(line)["timestamp"]
                for line in (out1 / "trace.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            self.assertGreater(len(timestamps), 0)
            for a, b in zip(timestamps, timestamps[1:]):
                self.assertLessEqual(a, b + 1e-12)

    def test_mmpp2_storm_and_dtmc_decision_chain(self) -> None:
        raw = json.loads((APP_ROOT / "configs" / "sample_config.json").read_text(encoding="utf-8"))
        for node, cap in zip(raw["nodes"], (32, 16, 64, "inf", 8, "inf")):
            node["capacity"] = cap
        raw["sources"][0]["distribution"] = "mmpp2"
        raw["sources"][0]["rate"] = [5.0, 25.0]
        raw["sources"][0]["scenario_config"] = {
            "rates": [5.0, 25.0],
            "transition_matrix": [[-0.05, 0.05], [0.20, -0.20]],
            "initial_state": 0,
            "branch_profiles": [[0.85, 0.05, 0.10], [0.10, 0.40, 0.50]],
            "decision_matrix": [
                [0.7, 0.2, 0.1],
                [0.2, 0.5, 0.3],
                [0.1, 0.2, 0.7],
            ],
            "initial_decision": "NORMAL",
        }
        raw["run"]["H"] = 400.0

        with tempfile.TemporaryDirectory() as tmp:
            cfg = validate_config_dict(raw)
            summary = run_from_config(cfg, output_dir=Path(tmp), write_outputs=True)
            self.assertTrue(summary["verification"]["conservation_ok"])
            self.assertTrue(summary["verification"]["causality_ok"])

            jobs = [
                json.loads(line)
                for line in (Path(tmp) / "jobs.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            sensor_jobs = [j for j in jobs if j["job_type"] == "SENSOR"]
            states = {j["markov_state"] for j in sensor_jobs}
            self.assertEqual(states, {0, 1})

            # Theoretical MMPP-2 mean rate is 9.0 > nominal 5.0
            mean_rate = len(sensor_jobs) / cfg.run.horizon
            self.assertGreater(mean_rate, 6.0)

            # All SENSOR jobs passing S2 must have valid DTMC ai_decision
            decisions = {j["ai_decision"] for j in sensor_jobs}
            self.assertTrue(decisions.issubset({"NORMAL", "ALERT", "INTERVENTION"}))
            self.assertEqual(decisions, {"NORMAL", "ALERT", "INTERVENTION"})

            # Any ESCALATED SENSOR job that reached Sink must keep outcome == "O3"
            escalated_at_sink = [
                j for j in sensor_jobs
                if j["action_status"] == "ESCALATED" and j["t_sink"] is not None
            ]
            for ej in escalated_at_sink:
                self.assertEqual(ej["outcome"], "O3")


if __name__ == "__main__":
    unittest.main()
