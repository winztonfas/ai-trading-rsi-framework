"""Small POSIX experiment journal. Every commit preserves the previous byte prefix.

Use a trusted copy of the head hash to detect suffix deletion or a rewritten
chain. Local checksums alone cannot protect against replacement of the file.
"""

import fcntl
import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

from .._canonical import digest, encode
from ..layer1_research.spec import StrategySpec
from .replay_gate import Episodes, Gate, GateResult, paired_replay


@dataclass(frozen=True, slots=True)
class Trial:
    id: str
    hypothesis: str
    predicted_effect: str
    gate: Gate
    worst_case: str
    judge_by: date
    spec_hash: str
    registered_at: int
    started_at: int | None = None
    candidate_hash: str | None = None
    trial_count: int | None = None
    judged_at: int | None = None
    verdict: str | None = None
    result: GateResult | None = None
    error: str | None = None


class _Journal:
    """Rebuild the current rows from register, tighten, start and verdict events."""

    def __init__(self, raw: bytes, checkpoint: str | None):
        self.raw = raw
        self.rows: dict[str, Trial] = {}
        self.head = "0" * 64
        self.sequence = 0
        for line in raw.splitlines(keepends=True):
            event = json.loads(line)
            if encode(event) + b"\n" != line:
                raise ValueError("Damaged registry line")
            checksum = event.pop("hash")
            if event["previous_hash"] != self.head or digest(event) != checksum:
                raise ValueError("Broken registry hash chain")
            self.apply(event)
            self.head = checksum
            if self.head == checkpoint:
                checkpoint = None
        if checkpoint is not None:
            raise ValueError("The journal lost a previously committed entry")

    def apply(self, event: dict) -> Trial:
        seq, kind, key = event["sequence"], event["kind"], event["id"]
        if seq != self.sequence + 1:
            raise ValueError("Invalid sequence")
        if kind == "register":
            if key in self.rows:
                raise ValueError(f"Duplicate trial {key}")
            row = Trial(
                id=key, hypothesis=event["hypothesis"],
                predicted_effect=event["predicted_effect"], gate=Gate(**event["gate"]),
                worst_case=event["worst_case"], judge_by=date.fromisoformat(event["judge_by"]),
                spec_hash=event["spec_hash"], registered_at=seq,
            )
        else:
            if key not in self.rows:
                raise KeyError(f"Unregistered trial {key}")
            row = self.rows[key]
            if row.judged_at is not None:
                raise ValueError("Verdict is final")
            if kind == "verdict":
                if row.started_at is None:
                    raise ValueError("Evaluation has not started")
                data = event.get("result")
                result = None
                if data is not None:
                    if data["interval"] is not None:
                        data = dict(data, interval=tuple(data["interval"]))
                    result = GateResult(**data)
                verdict = "PASS" if result and result.passed else "FAIL"
                if event["verdict"] != verdict:
                    raise ValueError("Verdict disagrees with evidence")
                row = replace(
                    row, judged_at=seq, verdict=verdict, result=result, error=event.get("error")
                )
            elif row.started_at is not None:
                raise ValueError("Evaluation already started")
            elif kind == "tighten":
                gate = Gate(**event["gate"])
                if not gate.stricter_than(row.gate):
                    raise ValueError("Only a stricter gate is permitted")
                row = replace(row, gate=gate)
            elif kind == "start":
                if row.spec_hash != event["spec_hash"]:
                    raise ValueError("Incumbent differs from registration")
                row = replace(
                    row, started_at=seq, candidate_hash=event["candidate_hash"],
                    trial_count=len(self.rows),
                )
            else:
                raise ValueError("Unknown event")
        self.rows[key] = row
        self.sequence = seq
        return row


class Registry:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._checkpoint: str | None = None

    def _read(self) -> _Journal:
        checkpoint = self._checkpoint
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            raw = b""
        return _Journal(raw, checkpoint)

    @property
    def head(self) -> str:
        return self._read().head

    def verify_integrity(self, expected_head: str | None = None) -> bool:
        try:
            head = self.head
            return expected_head is None or head == expected_head
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            return False

    @property
    def trial_count(self) -> int:
        return len(self._read().rows)

    def get(self, id: str) -> Trial:
        return self._read().rows[id]

    def overdue(self, today: date) -> list[Trial]:
        return [
            row for row in self._read().rows.values()
            if row.judged_at is None and row.judge_by < today
        ]

    def _append(self, kind: str, key: str, **payload) -> Trial:
        # Lock a stable sibling because replacing the journal changes its inode.
        with self.path.with_name(self.path.name + ".lock").open("ab") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            journal = self._read()
            event = dict(
                kind=kind, id=key, sequence=journal.sequence + 1,
                previous_hash=journal.head, **payload,
            )
            row = journal.apply(event)
            checksum = digest(event)
            line = encode(dict(event, hash=checksum)) + b"\n"
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as temp:
                staged = Path(temp.name)
                try:
                    temp.write(journal.raw)
                    temp.write(line)
                    temp.flush()
                    os.fsync(temp.fileno())
                    os.replace(staged, self.path)
                    self._checkpoint = checksum
                finally:
                    staged.unlink(missing_ok=True)
            return row

    def register(
        self, id: str, *, hypothesis: str, predicted_effect: str, gate: Gate,
        worst_case: str, judge_by: date, incumbent: StrategySpec,
    ) -> Trial:
        if not all(type(x) is str and x.strip() for x in (id, hypothesis, predicted_effect, worst_case)):
            raise ValueError("Complete all registration fields")
        if type(judge_by) is not date or type(gate) is not Gate:
            raise TypeError("Supply a date and a structured Gate")
        if not incumbent.verify_hash():
            raise ValueError("Damaged incumbent")
        return self._append(
            "register", id, hypothesis=hypothesis, predicted_effect=predicted_effect,
            gate=asdict(gate), worst_case=worst_case, judge_by=judge_by.isoformat(),
            spec_hash=incumbent.content_hash,
        )

    def tighten(self, id: str, gate: Gate) -> Trial:
        return self._append("tighten", id, gate=asdict(gate))

    def evaluate(
        self, id: str, incumbent: StrategySpec, candidate: StrategySpec,
        replay: Callable[[StrategySpec, StrategySpec], tuple[Episodes, Episodes]],
    ) -> GateResult:
        """Commit the start and freeze N before calling the replay producer once."""
        if not incumbent.verify_hash() or not candidate.verify_hash():
            raise ValueError("Damaged spec")
        if candidate.parent_hash != incumbent.content_hash or candidate.version != incumbent.version + 1:
            raise ValueError("Candidate must descend directly from the incumbent")
        if candidate.market != incumbent.market or candidate.data_split != incumbent.data_split:
            raise ValueError("Paired trials must keep the incumbent market and data split")
        trial = self._append(
            "start", id, spec_hash=incumbent.content_hash, candidate_hash=candidate.content_hash,
        )
        try:
            base, proposed = replay(incumbent, candidate)
            window = incumbent.data_split.get("replay")
            result = paired_replay(
                base, proposed, trial.gate, trial_count=trial.trial_count,
                expected_days=range(*window) if window else None,
            )
        except Exception as exc:
            self._append("verdict", id, verdict="FAIL", error=type(exc).__name__)
            raise
        self._append("verdict", id, verdict="PASS" if result.passed else "FAIL", result=asdict(result))
        return result
