"""Bounded Top-K priority queue and event-time sliding frequency map."""

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from heapq import heappop, heappush, heapreplace

Key = tuple[int, str]
MAX_K = 100


@dataclass(frozen=True)
class Candidate:
    key: Key
    count: int
    score: float
    example: int

    def __lt__(self, other: "Candidate") -> bool:
        # The worst retained candidate is the cheapest to remove.
        if self.score != other.score:
            return self.score < other.score
        return self.key > other.key


def top_k(groups: Iterable[Candidate], k: int) -> list[Candidate]:
    if not 1 <= k <= MAX_K:
        raise ValueError("K must be between 1 and 100")
    heap: list[Candidate] = []
    for group in groups:
        if len(heap) < k:
            heappush(heap, group)
        elif heap[0] < group:
            heapreplace(heap, group)
    return [heappop(heap) for _ in range(len(heap))][::-1]


@dataclass
class Sample:
    at: datetime
    key: Key
    micros: int
    row_id: int


@dataclass
class Aggregate:
    count: int = 0
    micros: int = 0
    example: int = 0


class SlidingWindow:
    """Advance monotonically over ordered samples. End is exclusive."""

    def __init__(self, width: timedelta):
        if width <= timedelta(0):
            raise ValueError("Positive duration required")
        self.width = width
        self.events: deque[Sample] = deque()
        self.groups: dict[Key, Aggregate] = {}
        self.end = datetime.min

    def add(self, sample: Sample):
        if sample.at < self.end or (self.events and sample.at < self.events[-1].at):
            raise ValueError("Samples must arrive in event-time order")
        self.events.append(sample)
        group = self.groups.setdefault(sample.key, Aggregate())
        group.count += 1
        group.micros += sample.micros
        group.example = sample.row_id

    def advance(self, end: datetime):
        if end < self.end or (self.events and self.events[-1].at >= end):
            raise ValueError("Window must end after all added samples")
        self.end = end
        cutoff = end - self.width
        while self.events and self.events[0].at < cutoff:
            sample = self.events.popleft()
            group = self.groups[sample.key]
            group.count -= 1
            group.micros -= sample.micros
            if not group.count:
                del self.groups[sample.key]

    def rank(self, k: int, latency: bool = False):
        return top_k(
            (
                Candidate(
                    key, g.count, g.micros / g.count / 1000 if latency else g.count, g.example
                )
                for key, g in self.groups.items()
            ),
            k,
        )
