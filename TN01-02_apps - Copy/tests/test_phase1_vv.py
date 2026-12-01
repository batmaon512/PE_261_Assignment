"""Phase 1 Verification & Validation tests (Matrix Mode: H=5 walkthrough, 6 queue families, Jackson network)."""

from __future__ import annotations

import logging
import math
import sys
import unittest
from pathlib import Path
from typing import Dict, List

_APP_ROOT = Path(__file__).resolve().parents[1]
if str(_APP_ROOT) not in sys.path:
    sys.path.insert(0, str(_APP_ROOT))

from edge_gateway.config_loader import validate_config_dict
from edge_gateway.runner import run_from_config

# Silence noisy bkitevsim INFO/WARNING logs during multi-replication V&V runs
logging.getLogger("bkitevsim").setLevel(logging.ERROR)


def _make_single_queue_dict(
    lam: float,
    mu: float,
    servers: int | str,
    capacity: int | str,
    horizon: float = 5000.0,
    seed: int = 100,
    replication: int = 0,
    service_dist: str = "exponential",
    discipline: str = "FIFO",
    overflow_policy: str = "DROP",
    max_jobs: int | None = None,
) -> dict:
    return {
        "mode": "matrix",
        "source": {
            "id": 0,
            "rate": lam,
            "distribution": "exponential",
            "calling_population": "inf",
            "max_jobs": max_jobs,
            "entry_node_id": 1,
        },
        "nodes": [
            {
                "id": 1,
                "name": "Q1",
                "mu": mu,
                "service_dist": service_dist,
                "servers": servers,
                "capacity": capacity,
                "discipline": discipline,
                "overflow_policy": overflow_policy,
            }
        ],
        "links": [],
        "routing": {"1": {"2": 1.0}},
        "sink": {"id": 2},
        "run": {"H": horizon, "seed": seed, "replication": replication},
    }


def _mmck_theory(lam: float, mu: float, c: int, K: int) -> Dict[str, float]:
    """Exact steady-state birth-death formulas for M/M/c/K (K >= c)."""
    a = lam / mu
    p_unnorm: List[float] = []
    for n in range(K + 1):
        if n < c:
            p_unnorm.append((a**n) / math.factorial(n))
        else:
            p_unnorm.append((a**n) / (math.factorial(c) * (c ** (n - c))))
    p0 = 1.0 / sum(p_unnorm)
    probs = [v * p0 for v in p_unnorm]
    pb = probs[K]
    L = sum(n * probs[n] for n in range(K + 1))
    Lq = sum((n - c) * probs[n] for n in range(c + 1, K + 1))
    rho = sum(min(n, c) * probs[n] for n in range(K + 1)) / c
    lam_eff = lam * (1.0 - pb)
    W = L / lam_eff
    Wq = Lq / lam_eff
    return {"P_B": pb, "L": L, "Lq": Lq, "rho": rho, "W": W, "Wq": Wq}


def _mmc_theory(lam: float, mu: float, c: int) -> Dict[str, float]:
    """Exact steady-state Erlang-C formulas for M/M/c (lam < c*mu)."""
    a = lam / mu
    rho = a / c
    sum_terms = sum((a**n) / math.factorial(n) for n in range(c))
    last_term = ((a**c) / math.factorial(c)) * (1.0 / (1.0 - rho))
    p0 = 1.0 / (sum_terms + last_term)
    p_wait = last_term * p0
    Lq = p_wait * rho / (1.0 - rho)
    L = Lq + a
    return {"L": L, "Lq": Lq, "rho": rho, "W": L / lam, "Wq": Lq / lam}


def _run_replications(raw_cfg: dict, num_reps: int = 5) -> List[dict]:
    results = []
    for rep in range(num_reps):
        cfg_dict = dict(raw_cfg)
        cfg_dict["run"] = {**raw_cfg["run"], "replication": rep}
        cfg = validate_config_dict(cfg_dict)
        results.append(
            run_from_config(cfg, record_trace=False, write_outputs=False, save_node_samples=False)
        )
    return results


class TestPhase1VV(unittest.TestCase):
    def test_deterministic_walkthrough_h5(self) -> None:
        """Exact hand-calculated check from part2.tex#L422: H=5, arr=(1,svc=2),(2,svc=1)."""
        raw = _make_single_queue_dict(
            lam=1.0, mu=1.0, servers=1, capacity="inf", horizon=5.0, max_jobs=2
        )
        cfg = validate_config_dict(raw)
        summary = run_from_config(
            cfg,
            record_trace=True,
            write_outputs=False,
            scheduled_arrivals_by_source={0: [(1.0, 2.0), (2.0, 1.0)]},
        )
        node = summary["node_stats"][1]
        sink = summary["sink_stats"]
        ver = summary["verification"]

        self.assertTrue(ver["causality_ok"])
        self.assertTrue(ver["conservation_ok"])
        self.assertAlmostEqual(node["area_q"], 1.0, places=9)
        self.assertAlmostEqual(node["mean_queue_length"], 0.2, places=9)
        self.assertAlmostEqual(node["area_busy"], 3.0, places=9)
        self.assertAlmostEqual(node["utilization"], 0.6, places=9)
        self.assertEqual(sink["completed_count"], 2)
        self.assertAlmostEqual(sink["mean_sojourn_time"], 2.0, places=9)

    def test_mm1_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=4.0, mu=5.0, servers=1, capacity="inf", horizon=8000.0, seed=11)
        reps = _run_replications(raw, num_reps=5)
        avg_l = sum(r["node_stats"][1]["mean_occupancy"] for r in reps) / len(reps)
        avg_lq = sum(r["node_stats"][1]["mean_queue_length"] for r in reps) / len(reps)
        avg_rho = sum(r["node_stats"][1]["utilization"] for r in reps) / len(reps)
        avg_w = sum(r["sink_stats"]["mean_sojourn_time"] for r in reps) / len(reps)
        avg_x = sum(r["sink_stats"]["throughput"] for r in reps) / len(reps)

        # Theory: rho=0.8, L=4.0, Lq=3.2, W=1.0
        self.assertLess(abs(avg_rho - 0.8) / 0.8, 0.05)
        self.assertLess(abs(avg_l - 4.0) / 4.0, 0.05)
        self.assertLess(abs(avg_lq - 3.2) / 3.2, 0.05)
        self.assertLess(abs(avg_w - 1.0) / 1.0, 0.05)
        # Little's Law: L = X * W
        self.assertLess(abs(avg_l - avg_x * avg_w) / avg_l, 0.02)

    def test_mm1k_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=4.0, mu=5.0, servers=1, capacity=5, horizon=6000.0, seed=22)
        th = _mmck_theory(4.0, 5.0, 1, 5)
        reps = _run_replications(raw, num_reps=5)
        avg_pb = sum(r["node_stats"][1]["loss_probability"] for r in reps) / len(reps)
        avg_l = sum(r["node_stats"][1]["mean_occupancy"] for r in reps) / len(reps)
        avg_rho = sum(r["node_stats"][1]["utilization"] for r in reps) / len(reps)

        self.assertLess(abs(avg_pb - th["P_B"]) / th["P_B"], 0.05)
        self.assertLess(abs(avg_l - th["L"]) / th["L"], 0.05)
        self.assertLess(abs(avg_rho - th["rho"]) / th["rho"], 0.05)

    def test_mm_inf_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=6.0, mu=2.0, servers="inf", capacity="inf", horizon=5000.0, seed=33)
        reps = _run_replications(raw, num_reps=5)
        avg_busy = sum(r["node_stats"][1]["mean_busy_servers"] for r in reps) / len(reps)
        avg_lq = sum(r["node_stats"][1]["mean_queue_length"] for r in reps) / len(reps)
        avg_w = sum(r["sink_stats"]["mean_sojourn_time"] for r in reps) / len(reps)

        self.assertIsNone(reps[0]["node_stats"][1]["utilization"])
        self.assertEqual(avg_lq, 0.0)
        self.assertLess(abs(avg_busy - 3.0) / 3.0, 0.05)
        self.assertLess(abs(avg_w - 0.5) / 0.5, 0.05)

    def test_mmnn_erlang_b_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=6.0, mu=2.0, servers=4, capacity=4, horizon=6000.0, seed=44)
        th = _mmck_theory(6.0, 2.0, 4, 4)
        reps = _run_replications(raw, num_reps=5)
        avg_pb = sum(r["node_stats"][1]["loss_probability"] for r in reps) / len(reps)
        avg_l = sum(r["node_stats"][1]["mean_occupancy"] for r in reps) / len(reps)
        avg_lq = sum(r["node_stats"][1]["mean_queue_length"] for r in reps) / len(reps)

        self.assertEqual(avg_lq, 0.0)
        self.assertLess(abs(avg_pb - th["P_B"]) / th["P_B"], 0.05)
        self.assertLess(abs(avg_l - th["L"]) / th["L"], 0.05)

    def test_mmc_erlang_c_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=8.0, mu=3.0, servers=4, capacity="inf", horizon=6000.0, seed=55)
        th = _mmc_theory(8.0, 3.0, 4)
        reps = _run_replications(raw, num_reps=5)
        avg_l = sum(r["node_stats"][1]["mean_occupancy"] for r in reps) / len(reps)
        avg_lq = sum(r["node_stats"][1]["mean_queue_length"] for r in reps) / len(reps)
        avg_rho = sum(r["node_stats"][1]["utilization"] for r in reps) / len(reps)

        self.assertLess(abs(avg_rho - th["rho"]) / th["rho"], 0.05)
        self.assertLess(abs(avg_l - th["L"]) / th["L"], 0.05)
        self.assertLess(abs(avg_lq - th["Lq"]) / th["Lq"], 0.05)

    def test_mmck_analytical(self) -> None:
        raw = _make_single_queue_dict(lam=8.0, mu=3.0, servers=3, capacity=6, horizon=6000.0, seed=66)
        th = _mmck_theory(8.0, 3.0, 3, 6)
        reps = _run_replications(raw, num_reps=5)
        avg_pb = sum(r["node_stats"][1]["loss_probability"] for r in reps) / len(reps)
        avg_l = sum(r["node_stats"][1]["mean_occupancy"] for r in reps) / len(reps)
        avg_rho = sum(r["node_stats"][1]["utilization"] for r in reps) / len(reps)

        self.assertLess(abs(avg_pb - th["P_B"]) / th["P_B"], 0.05)
        self.assertLess(abs(avg_l - th["L"]) / th["L"], 0.05)
        self.assertLess(abs(avg_rho - th["rho"]) / th["rho"], 0.05)

    def test_jackson_reference_network(self) -> None:
        """Reference Jackson network (part2.tex#L250-L280): Lambda_2 = lambda / 0.48."""
        lam = 2.0
        H = 5000.0
        raw = {
            "mode": "matrix",
            "source": {
                "id": 0,
                "rate": lam,
                "distribution": "exponential",
                "calling_population": "inf",
                "entry_node_id": 1,
            },
            "nodes": [
                {"id": 1, "name": "IO", "mu": 5.0, "servers": 1, "capacity": "inf"},
                {"id": 2, "name": "CPU", "mu": 10.0, "servers": 1, "capacity": "inf"},
                {"id": 3, "name": "Printer", "mu": 5.0, "servers": 1, "capacity": "inf"},
                {"id": 4, "name": "Disk", "mu": 5.0, "servers": 1, "capacity": "inf"},
            ],
            "links": [],
            "routing": {
                "1": {"2": 1.0},
                "2": {"3": 0.4, "4": 0.6},
                "3": {"2": 1.0},
                "4": {"2": 0.2, "5": 0.8},
            },
            "sink": {"id": 5},
            "run": {"H": H, "seed": 77, "replication": 0},
        }
        reps = _run_replications(raw, num_reps=5)
        avg_lam2 = sum(r["node_stats"][2]["arrivals"] / H for r in reps) / len(reps)
        avg_x = sum(r["sink_stats"]["throughput"] for r in reps) / len(reps)
        expected_lam2 = lam / 0.48

        for r in reps:
            self.assertTrue(r["verification"]["causality_ok"])
            self.assertTrue(r["verification"]["conservation_ok"])
        self.assertLess(abs(avg_lam2 - expected_lam2) / expected_lam2, 0.05)
        self.assertLess(abs(avg_x - lam) / lam, 0.05)

    def test_overwrite_and_finite_population(self) -> None:
        raw = _make_single_queue_dict(
            lam=1.0, mu=1.0, servers=1, capacity=2, horizon=5.0,
            overflow_policy="OVERWRITE", max_jobs=3,
        )
        cfg = validate_config_dict(raw)
        summary = run_from_config(
            cfg,
            write_outputs=False,
            scheduled_arrivals_by_source={0: [(0.0, 2.0), (0.5, 1.0), (1.0, 1.0)]},
        )
        # Job 1 on server [0,2); Job 2 queued at 0.5 then overwritten by Job 3 at 1.0
        self.assertEqual(summary["node_stats"][1]["dropped"], 1)
        self.assertEqual(summary["sink_stats"]["completed_count"], 2)
        self.assertTrue(summary["verification"]["conservation_ok"])

        raw_pop = _make_single_queue_dict(
            lam=5.0, mu=1.0, servers=1, capacity="inf", horizon=20.0,
        )
        raw_pop["source"]["calling_population"] = 2
        cfg_pop = validate_config_dict(raw_pop)
        summary_pop = run_from_config(cfg_pop, write_outputs=False)
        self.assertLessEqual(summary_pop["source_stats"][0]["active_jobs"], 2)
        self.assertTrue(summary_pop["verification"]["conservation_ok"])

    def test_save_node_samples_and_visualize(self) -> None:
        import json
        import tempfile
        from edge_gateway.visualize import plot_node_timings

        raw = _make_single_queue_dict(lam=3.0, mu=5.0, servers=1, capacity="inf", horizon=50.0, seed=9)
        cfg = validate_config_dict(raw)

        with tempfile.TemporaryDirectory() as tmp:
            dir_on = Path(tmp) / "on"
            dir_off = Path(tmp) / "off"
            res_on = run_from_config(cfg, output_dir=dir_on, write_outputs=True, save_node_samples=True)
            res_off = run_from_config(cfg, output_dir=dir_off, write_outputs=True, save_node_samples=False)

            self.assertTrue((dir_on / "node_samples.json").exists())
            self.assertFalse((dir_off / "node_samples.json").exists())

            # Both sample-list mode and RunningStats mode must produce identical mean & variance
            s_on = res_on["node_stats"][1]
            s_off = res_off["node_stats"][1]
            self.assertAlmostEqual(s_on["mean_wait_time"], s_off["mean_wait_time"], places=9)
            self.assertAlmostEqual(s_on["var_wait_time"], s_off["var_wait_time"], places=9)
            self.assertAlmostEqual(s_on["mean_service_time"], s_off["mean_service_time"], places=9)
            self.assertAlmostEqual(s_on["var_service_time"], s_off["var_service_time"], places=9)
            self.assertAlmostEqual(s_on["mean_response_time"], s_off["mean_response_time"], places=9)
            self.assertAlmostEqual(s_on["var_response_time"], s_off["var_response_time"], places=9)

            samples = json.loads((dir_on / "node_samples.json").read_text(encoding="utf-8"))
            self.assertEqual(len(samples["1"]["response_times"]), s_on["completed_services"])

            plots = plot_node_timings(dir_on, node_ids=[1], metric="all")
            self.assertEqual(len(plots), 1)
            self.assertTrue(plots[0].exists())


if __name__ == "__main__":
    unittest.main()
