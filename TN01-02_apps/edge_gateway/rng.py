"""Deterministic per-stream PRNG manager using MT19937 and SHA-256 seeding."""

from __future__ import annotations

import hashlib
import random
from typing import Dict, Sequence, TypeVar

T = TypeVar("T")


def derive_uint64_seed(master_seed: int, replication: int, stream_name: str) -> int:
    """Derive a deterministic 64-bit unsigned seed via SHA-256.

    Matches the specification:
        Seed = uint64(SHA-256("seed:replication:stream-name"))
    """
    payload = f"{master_seed}:{replication}:{stream_name}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


class StreamManager:
    """Manages independent MT19937 random streams per simulation role/node."""

    def __init__(self, master_seed: int, replication: int = 0):
        self.master_seed = master_seed
        self.replication = replication
        self._streams: Dict[str, random.Random] = {}

    def get_stream(self, stream_name: str) -> random.Random:
        """Return (or lazily create) the independent Random instance for stream_name."""
        rng = self._streams.get(stream_name)
        if rng is None:
            sub_seed = derive_uint64_seed(self.master_seed, self.replication, stream_name)
            rng = random.Random(sub_seed)
            self._streams[stream_name] = rng
        return rng

    def random(self, stream_name: str) -> float:
        """Draw a uniform float in [0.0, 1.0) from the named stream."""
        return self.get_stream(stream_name).random()

    def expovariate(self, stream_name: str, rate: float) -> float:
        """Draw an exponentially distributed variate with rate > 0."""
        if rate <= 0:
            raise ValueError(f"Exponential rate must be positive, got {rate}")
        return self.get_stream(stream_name).expovariate(rate)

    def choose_weighted(
        self, stream_name: str, choices: Sequence[T], weights: Sequence[float]
    ) -> T:
        """Select one item from choices according to normalized weights."""
        if len(choices) != len(weights) or not choices:
            raise ValueError("choices and weights must be non-empty and have equal length")
        u = self.random(stream_name)
        cumulative = 0.0
        for choice, weight in zip(choices[:-1], weights[:-1]):
            cumulative += weight
            if u < cumulative:
                return choice
        return choices[-1]
