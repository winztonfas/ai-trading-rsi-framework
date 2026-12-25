"""Same-day loss reviews route proposed fixes for review without changing code."""

from dataclasses import dataclass
from datetime import date
from math import isfinite


_ROUTES = {
    "algorithm": "Pre-register a new hypothesis",
    "model": "Review a proposed model rule",
    "harness": "Add a deterministic guard and a regression test",
}


@dataclass(frozen=True, slots=True)
class LossReview:
    day: date
    market: str
    pnl: float
    cause: str
    evidence: str
    fix: str

    def __post_init__(self):
        if not isfinite(self.pnl) or self.pnl >= 0 or self.cause not in _ROUTES:
            raise ValueError("Expected a loss attributed to algorithm, model or harness")
        if not self.evidence.strip() or not self.fix.strip():
            raise ValueError("Record the evidence and proposed fix")

    @property
    def route(self) -> str:
        return _ROUTES[self.cause]
