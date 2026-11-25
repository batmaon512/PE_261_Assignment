"""Base Logical Process classes (Source, Process, Sink) on BkSysCoLogicalProcess."""

from __future__ import annotations

import math
from collections import deque
import statistics
from typing import Any, Deque, Dict, List, Optional, Tuple

from bkitevsim.core import BkSysCoLogicalProcess, Event

from ..models import Job, NodeConfig, SinkConfig, SourceConfig
from ..rng import StreamManager


class RunningStats:
    """Welford online accumulator for mean, variance, min, and max."""

    def __init__(self) -> None:
        self.count: int = 0
        self.mean: float = 0.0
        self._m2: float = 0.0
        self.total: float = 0.0

    def add(self, value: float) -> None:
        self.count += 1
        self.total += value
        delta = value - self.mean
        self.mean += delta / self.count
        delta2 = value - self.mean
        self._m2 += delta * delta2

    @property
    def variance(self) -> float:
        return self._m2 / (self.count - 1) if self.count > 1 else 0.0


class SimulationTracker:
    """Shared in-memory tracker for jobs, trace events, causality, and entity conservation."""

    def __init__(self, record_trace: bool = False, record_jobs: bool = True) -> None:
        self.record_trace = record_trace
        self.record_jobs = record_jobs
        self.jobs: List[Job] = []
        self.trace: List[Dict[str, Any]] = []
        self._next_job_id: int = 1
        self.last_event_time: float = 0.0
        self.causality_ok: bool = True
        self._sources_by_id: Dict[int, AbstractSourceLP] = {}

    def register_source(self, source_lp: AbstractSourceLP) -> None:
        self._sources_by_id[source_lp.lp_id] = source_lp

    def allocate_job_id(self) -> int:
        jid = self._next_job_id
        self._next_job_id += 1
        return jid

    def record_job(self, job: Job) -> None:
        if self.record_jobs:
            self.jobs.append(job)

    def mark_terminal(self, job: Job) -> None:
        job.lifecycle_state = "TERMINAL"
        for src in self._sources_by_id.values():
            if src.active_jobs > 0 and job.job_type == src.config.job_type:
                src.active_jobs -= 1
                break

    def log_event(self, event: Event, note: str = "") -> None:
        if event.timestamp < self.last_event_time - 1e-12:
            self.causality_ok = False
        if event.timestamp > self.last_event_time:
            self.last_event_time = event.timestamp
        if self.record_trace:
            self.trace.append({
                "timestamp": event.timestamp,
                "event_type": event.event_type,
                "sender_id": event.sender_id,
                "receiver_id": event.receiver_id,
                "note": note,
            })


class AbstractSourceLP(BkSysCoLogicalProcess):
    """Base Source LP generating jobs via self-scheduled CREATE events."""

    def __init__(
        self,
        config: SourceConfig,
        horizon: float,
        rng: StreamManager,
        tracker: SimulationTracker,
        scheduled_arrivals: Optional[List[Tuple[float, Optional[float]]]] = None,
    ) -> None:
        super().__init__(lp_id=config.id)
        self.config = config
        self.horizon = horizon
        self.rng = rng
        self.tracker = tracker
        self.generated_count: int = 0
        self.active_jobs: int = 0
        self._scheduled_arrivals = list(scheduled_arrivals) if scheduled_arrivals else None
        self._arrival_idx: int = 0
        self._stream_name = (
            "source-arrival" if config.id in (0, 10) else f"source-arrival-{config.id}"
        )
        self.tracker.register_source(self)

    def _sample_next_arrival_delta(self) -> float:
        rate = self.config.rate
        if isinstance(rate, list):
            rate = rate[0]
        return self.rng.expovariate(self._stream_name, float(rate))

    def _schedule_next_create(self, base_time: float) -> None:
        if self.config.max_jobs is not None and self.generated_count >= self.config.max_jobs:
            return
        if self._scheduled_arrivals is not None:
            if self._arrival_idx >= len(self._scheduled_arrivals):
                return
            next_t, fixed_svc = self._scheduled_arrivals[self._arrival_idx]
            self._arrival_idx += 1
            payload: Dict[str, Any] = {"kind": "arrival", "fixed_service_time": fixed_svc}
        else:
            next_t = base_time + self._sample_next_arrival_delta()
            payload = {"kind": "arrival"}

        if next_t <= self.horizon + 1e-12:
            self.send_event(
                Event(
                    timestamp=next_t,
                    sender_id=self.lp_id,
                    receiver_id=self.lp_id,
                    event_type="CREATE",
                    payload=payload,
                )
            )

    async def coroutine_run(self) -> None:
        self._schedule_next_create(0.0)
        if self._event_loop is not None:
            await self.wait_until(self._event_loop.end_time)

    def create_job(self, t_now: float, payload: Dict[str, Any]) -> Job:
        """Instantiate a new Job; subclasses may attach Markov/Gateway metadata."""
        job = Job(
            job_id=self.tracker.allocate_job_id(),
            t_arr=t_now,
            job_type=self.config.job_type,
            flow_class=self.config.flow_class,
        )
        if payload.get("fixed_service_time") is not None:
            job._fixed_service_time = payload["fixed_service_time"]  # type: ignore[attr-defined]
        return job

    def handle_event(self, event: Event) -> None:
        self.tracker.log_event(event)
        if event.event_type != "CREATE":
            return

        t_now = event.timestamp
        if t_now > self.horizon + 1e-12:
            return
        if self.config.max_jobs is not None and self.generated_count >= self.config.max_jobs:
            return

        payload = event.payload or {}
        if self.active_jobs < self.config.calling_population:
            job = self.create_job(t_now, payload)
            job.lifecycle_state = "TRANSIT"
            self.generated_count += 1
            self.active_jobs += 1
            self.tracker.record_job(job)

            self.send_event(
                Event(
                    timestamp=t_now,
                    sender_id=self.lp_id,
                    receiver_id=self.config.entry_node_id,
                    event_type="ARRIVAL",
                    payload=job,
                )
            )

        self._schedule_next_create(t_now)

    def finalize(self, end_time: float) -> Dict[str, Any]:
        return {
            "lp_id": self.lp_id,
            "generated_count": self.generated_count,
            "active_jobs": self.active_jobs,
        }


class AbstractProcessLP(BkSysCoLogicalProcess):
    """Base Process Node (A/S/c/B) LP using Approach A in END_SERVICE."""

    def __init__(
        self,
        config: NodeConfig,
        rng: StreamManager,
        tracker: SimulationTracker,
        routing_row: Optional[Dict[int, float]] = None,
        link_delays: Optional[Dict[int, float]] = None,
        save_samples: bool = True,
    ) -> None:
        super().__init__(lp_id=config.id)
        self.config = config
        self.rng = rng
        self.tracker = tracker
        self.routing_row = routing_row or {}
        self.link_delays = link_delays or {}
        self.save_samples = save_samples

        self.n_srv: int = 0
        self.queue: Deque[Job] = deque()
        self.in_service: Dict[str, Job] = {}
        self._enter_node_times: Dict[int, float] = {}

        # Time-weighted area accumulators
        self.t_last: float = 0.0
        self.area_q: float = 0.0
        self.area_busy: float = 0.0
        self._finalized: bool = False
        self.state_invariants_ok: bool = True

        # Node counters & response statistics
        self.arrivals_count: int = 0
        self.admitted_count: int = 0
        self.completed_services: int = 0
        self.dropped_count: int = 0
        self.wait_samples: List[float] = []
        self.service_samples: List[float] = []
        self.response_samples: List[float] = []
        self.wait_stats: Optional[RunningStats] = None if save_samples else RunningStats()
        self.service_stats: Optional[RunningStats] = None if save_samples else RunningStats()
        self.response_stats: Optional[RunningStats] = None if save_samples else RunningStats()

    async def coroutine_run(self) -> None:
        if self._event_loop is not None:
            await self.wait_until(self._event_loop.end_time)

    def _update_area_integrals(self, t_now: float) -> None:
        dt = t_now - self.t_last
        if dt > 0.0:
            self.area_q += len(self.queue) * dt
            self.area_busy += self.n_srv * dt
            self.t_last = t_now

    def _sample_service_time(self, job: Job) -> float:
        fixed = getattr(job, "_fixed_service_time", None)
        if fixed is not None:
            return float(fixed)
        if self.config.service_dist == "deterministic":
            return 1.0 / self.config.mu
        return self.rng.expovariate(f"service-{self.lp_id}", self.config.mu)

    def _start_service(self, job: Job, t_now: float) -> None:
        self.n_srv += 1
        job.lifecycle_state = "SERVICE"
        service_id = f"{self.lp_id}-{job.job_id}-{job.visit_id}"
        self.in_service[service_id] = job

        enter_t = self._enter_node_times.get(job.job_id, t_now)
        wait_t = t_now - enter_t
        if self.save_samples:
            self.wait_samples.append(wait_t)
        elif self.wait_stats is not None:
            self.wait_stats.add(wait_t)

        dt_srv = self._sample_service_time(job)
        if self.save_samples:
            self.service_samples.append(dt_srv)
        elif self.service_stats is not None:
            self.service_stats.add(dt_srv)
        self.send_event(
            Event(
                timestamp=t_now + dt_srv,
                sender_id=self.lp_id,
                receiver_id=self.lp_id,
                event_type="END_SERVICE",
                payload={"service_id": service_id},
            )
        )

    def _pop_next_queued(self) -> Job:
        if self.config.discipline == "LIFO":
            return self.queue.pop()
        return self.queue.popleft()

    def on_admission(self, job: Job, t_now: float) -> None:
        """Hook called when a job is admitted to the station (server or queue)."""

    def on_admission_fail(self, job: Job, t_now: float) -> None:
        """Hook called when a job is dropped/evicted due to full capacity."""
        job.action_status = "DROPPED"
        job.outcome_reason = f"buffer_full_node_{self.lp_id}"

    def on_service_complete(self, completed_job: Job, t_now: float) -> Optional[int]:
        """Hook returning next LP ID (or None to drop/cancel); defaults to Matrix routing."""
        if not self.routing_row:
            return None
        targets = list(self.routing_row.keys())
        weights = list(self.routing_row.values())
        return self.rng.choose_weighted(f"route-{self.lp_id}", targets, weights)

    def _handle_arrival(self, event: Event, t_now: float) -> None:
        job: Job = event.payload
        self.arrivals_count += 1

        if self.n_srv + len(self.queue) >= self.config.capacity:
            self.dropped_count += 1
            if self.config.overflow_policy == "OVERWRITE" and len(self.queue) > 0:
                evicted = self.queue.popleft()
                self._enter_node_times.pop(evicted.job_id, None)
                self.on_admission_fail(evicted, t_now)
                self.tracker.mark_terminal(evicted)
            else:
                self.on_admission_fail(job, t_now)
                self.tracker.mark_terminal(job)
                return

        job.next_visit()
        self.admitted_count += 1
        self._enter_node_times[job.job_id] = t_now
        self.on_admission(job, t_now)

        if self.n_srv < self.config.servers:
            self._start_service(job, t_now)
        else:
            job.lifecycle_state = "WAITING"
            self.queue.append(job)

    def _handle_end_service(self, event: Event, t_now: float) -> None:
        self.n_srv -= 1
        service_id = event.payload["service_id"]
        completed_job = self.in_service.pop(service_id)
        enter_t = self._enter_node_times.pop(completed_job.job_id, t_now)
        resp_t = t_now - enter_t
        if self.save_samples:
            self.response_samples.append(resp_t)
        elif self.response_stats is not None:
            self.response_stats.add(resp_t)
        self.completed_services += 1

        # Promote next waiting job only when queue is non-empty
        if len(self.queue) > 0:
            next_job = self._pop_next_queued()
            self._start_service(next_job, t_now)

        # Route and forward completed_job
        next_lp_id = self.on_service_complete(completed_job, t_now)
        if next_lp_id is not None:
            completed_job.lifecycle_state = "TRANSIT"
            delay = self.link_delays.get(next_lp_id, 0.0)
            self.send_event(
                Event(
                    timestamp=t_now + delay,
                    sender_id=self.lp_id,
                    receiver_id=next_lp_id,
                    event_type="ARRIVAL",
                    payload=completed_job,
                )
            )
        else:
            self.tracker.mark_terminal(completed_job)

    def handle_event(self, event: Event) -> None:
        self.tracker.log_event(event)
        t_now = event.timestamp
        self._update_area_integrals(t_now)

        if event.event_type == "ARRIVAL":
            self._handle_arrival(event, t_now)
        elif event.event_type == "END_SERVICE":
            self._handle_end_service(event, t_now)

        if not (
            0 <= self.n_srv <= self.config.servers
            and (self.n_srv + len(self.queue)) <= self.config.capacity
        ):
            self.state_invariants_ok = False

    def finalize(self, end_time: float) -> Dict[str, Any]:
        if not self._finalized:
            if end_time > self.t_last:
                self._update_area_integrals(end_time)
            self._finalized = True

        mean_lq = self.area_q / end_time if end_time > 0 else 0.0
        mean_l = (self.area_q + self.area_busy) / end_time if end_time > 0 else 0.0
        mean_busy_servers = self.area_busy / end_time if end_time > 0 else 0.0
        utilization = (
            self.area_busy / (self.config.servers * end_time)
            if not math.isinf(self.config.servers) and end_time > 0
            else None
        )
        loss_prob = self.dropped_count / self.arrivals_count if self.arrivals_count > 0 else 0.0
        arrival_rate = self.arrivals_count / end_time if end_time > 0 else 0.0
        effective_arrival_rate = self.admitted_count / end_time if end_time > 0 else 0.0
        throughput = self.completed_services / end_time if end_time > 0 else 0.0

        def _summary_pair(
            samples: List[float], stats: Optional[RunningStats]
        ) -> Tuple[float, float]:
            if self.save_samples:
                if not samples:
                    return 0.0, 0.0
                m = statistics.fmean(samples)
                v = statistics.variance(samples) if len(samples) > 1 else 0.0
                return m, v
            assert stats is not None
            return stats.mean, stats.variance

        mean_wait, var_wait = _summary_pair(self.wait_samples, self.wait_stats)
        mean_svc, var_svc = _summary_pair(self.service_samples, self.service_stats)
        mean_resp, var_resp = _summary_pair(self.response_samples, self.response_stats)

        servers_val: Any = "inf" if math.isinf(self.config.servers) else int(self.config.servers)
        capacity_val: Any = "inf" if math.isinf(self.config.capacity) else int(self.config.capacity)

        return {
            "lp_id": self.lp_id,
            "name": self.config.name,
            "config": {
                "mu": self.config.mu,
                "service_dist": self.config.service_dist,
                "servers": servers_val,
                "capacity": capacity_val,
                "discipline": self.config.discipline,
                "overflow_policy": self.config.overflow_policy,
            },
            "arrivals": self.arrivals_count,
            "admitted": self.admitted_count,
            "completed_services": self.completed_services,
            "dropped": self.dropped_count,
            "arrival_rate": arrival_rate,
            "effective_arrival_rate": effective_arrival_rate,
            "throughput": throughput,
            "loss_probability": loss_prob,
            "area_q": self.area_q,
            "area_busy": self.area_busy,
            "mean_queue_length": mean_lq,
            "mean_occupancy": mean_l,
            "mean_busy_servers": mean_busy_servers,
            "utilization": utilization,
            "mean_wait_time": mean_wait,
            "var_wait_time": var_wait,
            "mean_service_time": mean_svc,
            "var_service_time": var_svc,
            "mean_response_time": mean_resp,
            "var_response_time": var_resp,
            "in_queue_at_end": len(self.queue),
            "in_service_at_end": len(self.in_service),
        }

    def get_samples_dict(self) -> Dict[str, Any]:
        """Return per-job timing sample lists recorded at this node."""
        return {
            "lp_id": self.lp_id,
            "name": self.config.name,
            "wait_times": self.wait_samples,
            "service_times": self.service_samples,
            "response_times": self.response_samples,
        }


class SinkLP(BkSysCoLogicalProcess):
    """Sink LP collecting completed jobs and computing End-to-End metrics."""

    def __init__(self, config: SinkConfig, tracker: SimulationTracker) -> None:
        super().__init__(lp_id=config.id)
        self.config = config
        self.tracker = tracker
        self.completed_count: int = 0
        self.sojourn_stats = RunningStats()
        self._end_time: float = 0.0

    async def coroutine_run(self) -> None:
        if self._event_loop is not None:
            await self.wait_until(self._event_loop.end_time)

    def on_job_completed(self, job: Job, t_now: float) -> None:
        """Hook for subclasses (e.g., GatewaySinkLP) to classify outcomes."""
        if job.outcome is None:
            job.outcome = "COMPLETED"

    def handle_event(self, event: Event) -> None:
        self.tracker.log_event(event)
        if event.event_type != "ARRIVAL":
            return

        job: Job = event.payload
        t_now = event.timestamp
        job.t_sink = t_now
        self.completed_count += 1
        self.sojourn_stats.add(t_now - job.t_arr)
        self.on_job_completed(job, t_now)
        self.tracker.mark_terminal(job)

    def finalize(self, end_time: float) -> Dict[str, Any]:
        self._end_time = end_time
        throughput = self.completed_count / end_time if end_time > 0 else 0.0
        return {
            "lp_id": self.lp_id,
            "completed_count": self.completed_count,
            "throughput": throughput,
            "mean_sojourn_time": self.sojourn_stats.mean,
            "var_sojourn_time": self.sojourn_stats.variance,
        }
