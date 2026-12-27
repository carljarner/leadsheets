"""Counts attempts, so nobody can go on guessing. Only kept in memory: the
counts start over with every deploy, and no IP address is written down."""

import time


class Limit:
    """At most `most` attempts in `seconds` for each name, e.g. an IP address."""

    def __init__(self, most: int, seconds: float):
        self.most = most
        self.seconds = seconds
        self._times: dict[str, list[float]] = {}

    def _recent(self, name: str) -> list[float]:
        since = time.monotonic() - self.seconds
        return [t for t in self._times.get(name, ()) if t > since]

    def reached(self, name: str) -> bool:
        return len(self._recent(name)) >= self.most

    def count(self, name: str) -> None:
        # Those with no recent ones go, or the list would only ever grow.
        self._times = {n: recent for n in self._times if (recent := self._recent(n))}
        self._times.setdefault(name, []).append(time.monotonic())

    def forget(self, name: str) -> None:
        self._times.pop(name, None)
