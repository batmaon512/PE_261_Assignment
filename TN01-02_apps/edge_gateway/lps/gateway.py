"""IoT Edge AI Gateway Logical Processes (Phase 2)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from bkitevsim.core import Event

from ..models import GatewayConfig, Job, NodeConfig, SinkConfig, SourceConfig
from ..rng import StreamManager
from .base import (
    AbstractProcessLP,
    AbstractSourceLP,
    RunningStats,
    SimulationTracker,
    SinkLP,
)

_DECISIONS = ("NORMAL", "ALERT", "INTERVENTION")
_DECISION_TO_IDX = {"NORMAL": 0, "ALERT": 1, "INTERVENTION": 2}


def _percentile(samples: List[float], q: float) -> Optional[float]:
    """Compute quantile q in [0, 1] using linear interpolation; None if empty."""
    if not samples:
        return None
    s = sorted(samples)
    if len(s) == 1:
        return s[0]
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    frac = pos - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


class SensorSourceLP(AbstractSourceLP):
    """Source 1 LP: generates SENSOR jobs under Poisson or MMPP-2 (and optional DTMC AI)."""

    def __init__(
        self,
        config: SourceConfig,
        horizon: float,
        rng: StreamManager,
        tracker: SimulationTracker,
        scheduled_arrivals: Optional[List[Tuple[float, Optional[float]]]] = None,
    ) -> None:
        super().__init__(
            config=config,
            horizon=horizon,
            rng=rng,
            tracker=tracker,
            scheduled_arrivals=scheduled_arrivals,
        )
        mp = config.markov_pattern
        self.markov_state: int = mp.initial_state if mp is not None else 0
        self._arrival_token: int = 0
        dc = config.decision_chain
        self._current_decision: str = dc.initial_decision if dc is not None else "NORMAL"

    def _current_arrival_rate(self) -> float:
        mp = self.config.markov_pattern
        if mp is not None:
            return float(mp.rates[self.markov_state])
        rate = self.config.rate
        if isinstance(rate, list):
            return float(rate[self.markov_state])
        return float(rate)

    def _sample_next_arrival_delta(self) -> float:
        return self.rng.expovariate(self._stream_name, self._current_arrival_rate())

    def _schedule_next_create(self, base_time: float) -> None:
        if self.config.max_jobs is not None and self.generated_count >= self.config.max_jobs:
            return
        if self._scheduled_arrivals is not None:
            super()._schedule_next_create(base_time)
            return

        next_t = base_time + self._sample_next_arrival_delta()
        if next_t <= self.horizon + 1e-12:
            self.send_event(
                Event(
                    timestamp=next_t,
                    sender_id=self.lp_id,
                    receiver_id=self.lp_id,
                    event_type="CREATE",
                    payload={"kind": "arrival", "arrival_token": self._arrival_token},
                )
            )

    def _schedule_next_phase(self, base_time: float) -> None:
        mp = self.config.markov_pattern
        if mp is None:
            return
        exit_rate = -mp.transition_matrix[self.markov_state][self.markov_state]
        if exit_rate <= 0.0:
            return
        delta = self.rng.expovariate(f"source-markov-phase-{self.lp_id}", exit_rate)
        next_t = base_time + delta
        if next_t <= self.horizon + 1e-12:
            self.send_event(
                Event(
                    timestamp=next_t,
                    sender_id=self.lp_id,
                    receiver_id=self.lp_id,
                    event_type="CREATE",
                    payload={"kind": "phase"},
                )
            )

    async def coroutine_run(self) -> None:
        self._schedule_next_create(0.0)
        if self.config.distribution == "mmpp2" and self.config.markov_pattern is not None:
            self._schedule_next_phase(0.0)
        if self._event_loop is not None:
            await self.wait_until(self._event_loop.end_time)

    def create_job(self, t_now: float, payload: Dict[str, Any]) -> Job:
        job = super().create_job(t_now, payload)
        job.markov_state = self.markov_state
        mp = self.config.markov_pattern
        if mp is not None and mp.branch_profiles is not None:
            job.branch_profile = mp.branch_profiles[self.markov_state]

        dc = self.config.decision_chain
        if dc is not None:
            row = dc.transition_matrix[_DECISION_TO_IDX[self._current_decision]]
            next_dec = self.rng.choose_weighted(
                f"decision-chain-{self.lp_id}", _DECISIONS, row
            )
            self._current_decision = next_dec
            job.ai_decision = next_dec
        return job

    def handle_event(self, event: Event) -> None:
        if event.event_type != "CREATE":
            return
        payload = event.payload or {}
        kind = payload.get("kind", "arrival")

        if kind == "phase":
            self.tracker.log_event(event, note="mmpp_phase")
            t_now = event.timestamp
            if t_now > self.horizon + 1e-12:
                return
            if self.config.max_jobs is not None and self.generated_count >= self.config.max_jobs:
                return
            mp = self.config.markov_pattern
            if mp is None:
                return
            cur = self.markov_state
            row = mp.transition_matrix[cur]
            exit_rate = -row[cur]
            other_states = [j for j in range(len(row)) if j != cur]
            weights = [row[j] / exit_rate for j in other_states]
            self.markov_state = self.rng.choose_weighted(
                f"source-markov-state-{self.lp_id}", other_states, weights
            )
            # Invalidate the old exponential arrival clock and start a fresh one at the new rate
            self._arrival_token += 1
            self._schedule_next_create(t_now)
            self._schedule_next_phase(t_now)
            return

        if (
            self.config.distribution == "mmpp2"
            and "arrival_token" in payload
            and payload["arrival_token"] != self._arrival_token
        ):
            self.tracker.log_event(event, note="mmpp_stale_arrival")
            return

        super().handle_event(event)


class CommandSourceLP(AbstractSourceLP):
    """Source 2 LP: generates remote CMD jobs entering S6 with flow_class=CMD_DOWNLINK."""


class _GatewayBaseProcessLP(AbstractProcessLP):
    """Shared base for S1..S6 holding GatewayConfig and station ID mapping."""

    def __init__(
        self,
        config: NodeConfig,
        gw: GatewayConfig,
        rng: StreamManager,
        tracker: SimulationTracker,
        link_delays: Optional[Dict[int, float]] = None,
        save_samples: bool = True,
    ) -> None:
        super().__init__(
            config=config,
            rng=rng,
            tracker=tracker,
            routing_row=None,
            link_delays=link_delays,
            save_samples=save_samples,
        )
        self.gw = gw
        self.station_map = gw.station_map


class LoRaReceiverLP(_GatewayBaseProcessLP):
    """S1 (M/M/1/K1): LoRaWAN receiver; buffer full or decode error -> O1."""

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "DROPPED"
        job.outcome = "O1"
        job.outcome_reason = "S1_buffer_full"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        if self.gw.p_err > 0.0 and self.rng.random(f"s1-decode-{self.lp_id}") < self.gw.p_err:
            completed_job.action_status = "DROPPED"
            completed_job.outcome = "O1"
            completed_job.outcome_reason = "S1_decode_error"
            return None
        return self.station_map["S2"]


class EdgeAILP(_GatewayBaseProcessLP):
    """S2 (M/M/c2/K2): Edge AI inference; routes to S3 (NORMAL), S4 (ALERT), or S5 (INTERVENTION)."""

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "DROPPED"
        job.outcome = "O1"
        job.outcome_reason = "S2_buffer_full"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        if completed_job.ai_decision not in _DECISIONS:
            probs = (
                completed_job.branch_profile
                if completed_job.branch_profile is not None
                else (self.gw.p23, self.gw.p24, self.gw.p25)
            )
            completed_job.ai_decision = self.rng.choose_weighted(
                f"s2-branch-{self.lp_id}", _DECISIONS, probs
            )

        if completed_job.ai_decision == "NORMAL":
            return self.station_map["S3"]
        if completed_job.ai_decision == "ALERT":
            return self.station_map["S4"]
        return self.station_map["S5"]


class StorageLP(_GatewayBaseProcessLP):
    """S3 (M/M/1/K3): Local Flash storage; convergence point for S2, S4, S5 -> S6."""

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "DROPPED"
        if job.job_type == "SENSOR":
            # Preserve O3 priority if already escalated at S5->S4 (per U-04 / O1..O7 priority)
            if job.outcome != "O3":
                job.outcome = "O4"
                job.outcome_reason = "S3_buffer_full"
        else:
            job.outcome = "CMD_LOG_DROPPED"
            job.outcome_reason = "S3_buffer_full"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        completed_job.flow_class = "LOG_UPLINK"
        return self.station_map["S6"]


class BuzzerLP(_GatewayBaseProcessLP):
    """S4 (M/M/1): Local Buzzer & Warning Light; sets t_react if unset, routes to S3."""

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "DROPPED"
        if job.job_type == "SENSOR" and job.outcome != "O3":
            job.outcome = "O4"
            job.outcome_reason = "S4_buffer_full"
        elif job.job_type == "CMD":
            job.outcome = "CMD_DROPPED"
            job.outcome_reason = "S4_buffer_full"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        if completed_job.t_react is None:
            completed_job.t_react = t_now
        if completed_job.action_status == "ESCALATED":
            if completed_job.job_type == "SENSOR":
                completed_job.outcome = "O3"
        else:
            completed_job.action_status = "ALERTED"
        return self.station_map["S3"]


class ValveControllerLP(_GatewayBaseProcessLP):
    """S5 (M/M/1/K5): Valve & Pump Controller serving both SENSOR and CMD with shared mu_5."""

    def __init__(
        self,
        config: NodeConfig,
        gw: GatewayConfig,
        rng: StreamManager,
        tracker: SimulationTracker,
        link_delays: Optional[Dict[int, float]] = None,
        save_samples: bool = True,
    ) -> None:
        super().__init__(
            config=config,
            gw=gw,
            rng=rng,
            tracker=tracker,
            link_delays=link_delays,
            save_samples=save_samples,
        )
        self.branch_retry_count: int = 0
        self.branch_escalate_count: int = 0
        self.branch_success_count: int = 0
        self.timeout_exceeded_count: int = 0
        self.retry_exceeded_count: int = 0
        self.both_exceeded_count: int = 0

    def on_admission(self, job: Job, t_now: float) -> None:
        if job.valve_start_time is None:
            job.valve_start_time = t_now
            job.valve_retries = 0

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "DROPPED"
        if job.job_type == "SENSOR":
            job.outcome = "O2"
            job.outcome_reason = "S5_buffer_full"
        else:
            job.outcome = "CMD_REJECTED"
            job.outcome_reason = "S5_buffer_full"

    def _escalate(self, completed_job: Job, t_now: float, reason: str) -> int:
        completed_job.action_status = "ESCALATED"
        completed_job.flow_class = "LOG_UPLINK"
        if completed_job.job_type == "SENSOR":
            completed_job.outcome = "O3"
            completed_job.outcome_reason = reason
        elif completed_job.t_cmd_done_s5 is None:
            completed_job.t_cmd_done_s5 = t_now
        self.branch_escalate_count += 1
        return self.station_map["S4"]

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        # Step 1: Check timeout (T_v) and retry limit (r_v) BEFORE branching
        start_t = (
            completed_job.valve_start_time
            if completed_job.valve_start_time is not None
            else t_now
        )
        timeout_over = (t_now - start_t) > self.gw.T_v
        retry_over = (completed_job.valve_retries or 0) > self.gw.r_v
        if timeout_over or retry_over:
            if timeout_over:
                self.timeout_exceeded_count += 1
            if retry_over:
                self.retry_exceeded_count += 1
            if timeout_over and retry_over:
                self.both_exceeded_count += 1
            return self._escalate(completed_job, t_now, "S5_retry_or_timeout_escalated")

        # Step 2: Branch between RETRY and SUCCESS
        denom = self.gw.p55 + self.gw.p53
        if denom <= 0.0:
            return self._escalate(completed_job, t_now, "S5_no_retry_success_path")

        branch = self.rng.choose_weighted(
            f"s5-branch-{self.lp_id}",
            ("RETRY", "SUCCESS"),
            (self.gw.p55 / denom, self.gw.p53 / denom),
        )

        if branch == "RETRY":
            completed_job.valve_retries = (completed_job.valve_retries or 0) + 1
            if completed_job.valve_retries > self.gw.r_v:
                self.retry_exceeded_count += 1
                return self._escalate(completed_job, t_now, "S5_retry_exceeded_escalated")
            self.branch_retry_count += 1
            return self.station_map["S5"]

        # SUCCESS (p53)
        completed_job.action_status = "INTERVENED"
        completed_job.flow_class = "LOG_UPLINK"
        if completed_job.t_react is None:
            completed_job.t_react = t_now
        if completed_job.job_type == "CMD" and completed_job.t_cmd_done_s5 is None:
            completed_job.t_cmd_done_s5 = t_now
        self.branch_success_count += 1
        return self.station_map["S3"]

    def finalize(self, end_time: float) -> Dict[str, Any]:
        stats = super().finalize(end_time)
        total = self.branch_retry_count + self.branch_escalate_count + self.branch_success_count
        stats["branch_stats"] = {
            "total_completed_branches": total,
            "counts": {
                "retry_S5": self.branch_retry_count,
                "escalate_S4": self.branch_escalate_count,
                "success_S3": self.branch_success_count,
            },
            "empirical_probs": {
                "p55_empirical": self.branch_retry_count / total if total > 0 else 0.0,
                "p54_empirical": self.branch_escalate_count / total if total > 0 else 0.0,
                "p53_empirical": self.branch_success_count / total if total > 0 else 0.0,
            },
            "limit_triggers": {
                "timeout_exceeded": self.timeout_exceeded_count,
                "retry_exceeded": self.retry_exceeded_count,
                "both_exceeded": self.both_exceeded_count,
            },
        }
        return stats


class CloudSyncLP(_GatewayBaseProcessLP):
    """S6 (M/M/c6): WAN & Cloud Server with 2-class routing (CMD_DOWNLINK vs LOG_UPLINK)."""

    def __init__(
        self,
        config: NodeConfig,
        gw: GatewayConfig,
        sink_id: int,
        rng: StreamManager,
        tracker: SimulationTracker,
        link_delays: Optional[Dict[int, float]] = None,
        save_samples: bool = True,
    ) -> None:
        super().__init__(
            config=config,
            gw=gw,
            rng=rng,
            tracker=tracker,
            link_delays=link_delays,
            save_samples=save_samples,
        )
        self.sink_id = sink_id
        self.up_retry_count: int = 0
        self.up_cancelled_count: int = 0
        self.up_success_count: int = 0
        self.up_timeout_count: int = 0
        self.up_retry_exceeded_count: int = 0
        self.up_both_exceeded_count: int = 0

        self.down_retry_count: int = 0
        self.down_cancelled_count: int = 0
        self.down_success_count: int = 0
        self.down_timeout_count: int = 0
        self.down_retry_exceeded_count: int = 0
        self.down_both_exceeded_count: int = 0

    def on_admission(self, job: Job, t_now: float) -> None:
        if job.cloud_start_time is None:
            job.cloud_start_time = t_now
            job.cloud_retries = 0

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        job.action_status = "CANCELLED"
        if job.job_type == "SENSOR":
            if job.outcome != "O3":
                job.outcome = "O5"
                job.outcome_reason = "S6_buffer_full"
        else:
            job.outcome = "CMD_CANCELLED"
            job.outcome_reason = "S6_buffer_full"

    def _cancel(
        self, completed_job: Job, is_down: bool, timeout_over: bool, retry_over: bool
    ) -> None:
        if is_down:
            self.down_cancelled_count += 1
            if timeout_over:
                self.down_timeout_count += 1
            if retry_over:
                self.down_retry_exceeded_count += 1
            if timeout_over and retry_over:
                self.down_both_exceeded_count += 1
        else:
            self.up_cancelled_count += 1
            if timeout_over:
                self.up_timeout_count += 1
            if retry_over:
                self.up_retry_exceeded_count += 1
            if timeout_over and retry_over:
                self.up_both_exceeded_count += 1

        completed_job.action_status = "CANCELLED"
        if completed_job.job_type == "SENSOR":
            if completed_job.outcome != "O3":
                completed_job.outcome = "O5"
                completed_job.outcome_reason = "S6_retry_or_timeout_cancelled"
        else:
            completed_job.outcome = "CMD_CANCELLED"
            completed_job.outcome_reason = "S6_retry_or_timeout_cancelled"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        is_down = completed_job.flow_class == "CMD_DOWNLINK"

        # Step 1: Check timeout (T_c) and retry limit (r_c) BEFORE branching
        start_t = (
            completed_job.cloud_start_time
            if completed_job.cloud_start_time is not None
            else t_now
        )
        timeout_over = (t_now - start_t) > self.gw.T_c
        retry_over = (completed_job.cloud_retries or 0) > self.gw.r_c
        if timeout_over or retry_over:
            self._cancel(completed_job, is_down, timeout_over, retry_over)
            return None

        # Step 2: Branch on network error (p66)
        if self.gw.p66 > 0.0 and self.rng.random(f"s6-net-{self.lp_id}") < self.gw.p66:
            completed_job.cloud_retries = (completed_job.cloud_retries or 0) + 1
            if completed_job.cloud_retries > self.gw.r_c:
                self._cancel(completed_job, is_down, False, True)
                return None
            if is_down:
                self.down_retry_count += 1
            else:
                self.up_retry_count += 1
            return self.station_map["S6"]

        if is_down:
            self.down_success_count += 1
            # Reset cloud retry state before descending to S5 so uplink visit starts clean (U-03)
            completed_job.cloud_retries = None
            completed_job.cloud_start_time = None
            return self.station_map["S5"]

        self.up_success_count += 1
        return self.sink_id

    def finalize(self, end_time: float) -> Dict[str, Any]:
        stats = super().finalize(end_time)
        up_total = self.up_retry_count + self.up_cancelled_count + self.up_success_count
        down_total = self.down_retry_count + self.down_cancelled_count + self.down_success_count
        total = up_total + down_total
        total_retry = self.up_retry_count + self.down_retry_count
        total_cancelled = self.up_cancelled_count + self.down_cancelled_count

        stats["branch_stats"] = {
            "total_completed_branches": total,
            "counts": {
                "retry_S6": total_retry,
                "cancelled": total_cancelled,
                "success_to_sink": self.up_success_count,
                "success_to_S5": self.down_success_count,
            },
            "empirical_probs": {
                "p66_retry": total_retry / total if total > 0 else 0.0,
                "p6_cancelled": total_cancelled / total if total > 0 else 0.0,
                "p6_to_sink": self.up_success_count / total if total > 0 else 0.0,
                "p6_to_S5": self.down_success_count / total if total > 0 else 0.0,
            },
            "limit_triggers": {
                "timeout_exceeded": self.up_timeout_count + self.down_timeout_count,
                "retry_exceeded": self.up_retry_exceeded_count + self.down_retry_exceeded_count,
                "both_exceeded": self.up_both_exceeded_count + self.down_both_exceeded_count,
            },
            "by_flow_class": {
                "upstream": {
                    "total": up_total,
                    "retry_S6": self.up_retry_count,
                    "cancelled": self.up_cancelled_count,
                    "success_to_sink": self.up_success_count,
                    "timeout_exceeded": self.up_timeout_count,
                    "retry_exceeded": self.up_retry_exceeded_count,
                    "both_exceeded": self.up_both_exceeded_count,
                },
                "downstream": {
                    "total": down_total,
                    "retry_S6": self.down_retry_count,
                    "cancelled": self.down_cancelled_count,
                    "success_to_S5": self.down_success_count,
                    "timeout_exceeded": self.down_timeout_count,
                    "retry_exceeded": self.down_retry_exceeded_count,
                    "both_exceeded": self.down_both_exceeded_count,
                },
            },
        }
        return stats


class GatewaySinkLP(SinkLP):
    """Gateway Sink LP: classifies O1-O7 for SENSOR and separates CMD metrics & T_loop."""

    def __init__(
        self,
        config: SinkConfig,
        gw: GatewayConfig,
        tracker: SimulationTracker,
    ) -> None:
        super().__init__(config=config, tracker=tracker)
        self.gw = gw
        self.sensor_completed_count: int = 0
        self.cmd_completed_count: int = 0
        self.t_react_samples: List[float] = []
        self.t_total_samples: List[float] = []
        self.t_loop_samples: List[float] = []
        self.t_react_stats = RunningStats()
        self.t_total_stats = RunningStats()
        self.t_loop_stats = RunningStats()

    def on_job_completed(self, job: Job, t_now: float) -> None:
        if job.job_type == "CMD":
            self.cmd_completed_count += 1
            if job.outcome is None:
                job.outcome = "CMD_COMPLETED"
            if job.t_cmd_done_s5 is not None:
                t_loop = job.t_cmd_done_s5 - job.t_arr
                self.t_loop_samples.append(t_loop)
                self.t_loop_stats.add(t_loop)
            return

        # SENSOR job
        self.sensor_completed_count += 1
        t_total = t_now - job.t_arr
        self.t_total_samples.append(t_total)
        self.t_total_stats.add(t_total)

        if job.t_react is not None:
            t_react_val = job.t_react - job.t_arr
            self.t_react_samples.append(t_react_val)
            self.t_react_stats.add(t_react_val)

        # Preserve O3 if escalated at S5 -> S4 (U-04)
        if job.outcome == "O3" or job.action_status == "ESCALATED":
            job.outcome = "O3"
            return

        react_ok = (
            True
            if job.t_react is None
            else (job.t_react - job.t_arr) <= self.gw.D_react
        )
        total_ok = t_total <= self.gw.D_total
        if react_ok and total_ok:
            job.outcome = "O7"
        else:
            job.outcome = "O6"
            job.outcome_reason = "deadline_missed"

    def finalize(self, end_time: float) -> Dict[str, Any]:
        base = super().finalize(end_time)

        outcome_counts: Dict[str, int] = {f"O{k}": 0 for k in range(1, 8)}
        sensor_total = 0
        sensor_unfinished = 0

        cmd_total = 0
        cmd_rejected = 0
        cmd_cancelled = 0
        cmd_log_dropped = 0
        cmd_unfinished = 0

        for job in self.tracker.jobs:
            if job.job_type == "SENSOR":
                sensor_total += 1
                if job.outcome in outcome_counts:
                    outcome_counts[job.outcome] += 1
                elif job.lifecycle_state != "TERMINAL":
                    sensor_unfinished += 1
            else:
                cmd_total += 1
                if job.outcome == "CMD_REJECTED":
                    cmd_rejected += 1
                elif job.outcome == "CMD_CANCELLED":
                    cmd_cancelled += 1
                elif job.outcome == "CMD_LOG_DROPPED":
                    cmd_log_dropped += 1
                elif job.lifecycle_state != "TERMINAL":
                    cmd_unfinished += 1

        outcome_probs = {
            k: (v / sensor_total if sensor_total > 0 else 0.0)
            for k, v in outcome_counts.items()
        }
        goodput = outcome_counts["O7"] / end_time if end_time > 0 else 0.0

        def _lat_summary(samples: List[float], stats: RunningStats) -> Dict[str, Any]:
            return {
                "count": stats.count,
                "mean": stats.mean if stats.count > 0 else None,
                "variance": stats.variance if stats.count > 1 else (0.0 if stats.count == 1 else None),
                "p95": _percentile(samples, 0.95),
                "p99": _percentile(samples, 0.99),
            }

        base.update(
            {
                "sensor_total": sensor_total,
                "sensor_completed": self.sensor_completed_count,
                "sensor_unfinished": sensor_unfinished,
                "outcomes": outcome_counts,
                "outcome_probs": outcome_probs,
                "goodput": goodput,
                "T_react": _lat_summary(self.t_react_samples, self.t_react_stats),
                "T_total": _lat_summary(self.t_total_samples, self.t_total_stats),
                "T_loop": _lat_summary(self.t_loop_samples, self.t_loop_stats),
                "cmd_stats": {
                    "total": cmd_total,
                    "completed": self.cmd_completed_count,
                    "rejected": cmd_rejected,
                    "cancelled": cmd_cancelled,
                    "log_dropped": cmd_log_dropped,
                    "unfinished": cmd_unfinished,
                    "success_rate": (
                        self.cmd_completed_count / cmd_total if cmd_total > 0 else 0.0
                    ),
                },
            }
        )
        return base
