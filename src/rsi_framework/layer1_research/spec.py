"""Lock a research decision, including the split and both per-contract costs."""

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from math import isfinite
from re import fullmatch
from types import MappingProxyType

from .._canonical import digest


def _freeze(value):
    """Detach every container from the caller, including lists inside mappings."""
    if isinstance(value, Mapping):
        if any(type(key) is not str for key in value):
            raise TypeError("Parameter keys must be strings")
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if value is None or type(value) in (str, int, float, bool):
        return value
    raise TypeError("Use JSON values for strategy inputs")


@dataclass(frozen=True, slots=True)
class StrategySpec:
    name: str
    market: str
    parameters: Mapping[str, object]
    data_split: Mapping[str, object]
    fee_per_contract: float
    slippage_per_contract: float
    version: int = 1
    parent_hash: str | None = None
    content_hash: str = ""

    def __post_init__(self):
        if not all(type(s) is str and s.strip() for s in (self.name, self.market)):
            raise ValueError("Name and market are required")
        if type(self.version) is not int or self.version < 1:
            raise ValueError("Version must be a positive integer")
        if self.version == 1:
            if self.parent_hash is not None:
                raise ValueError("The first version has no parent")
        elif type(self.parent_hash) is not str or not fullmatch("[0-9a-f]{64}", self.parent_hash):
            raise ValueError("A revision requires the previous hash")
        for cost in (self.fee_per_contract, self.slippage_per_contract):
            if type(cost) not in (float, int) or not isfinite(cost) or cost < 0:
                raise ValueError("Costs must be finite and nonnegative")
        if not isinstance(self.parameters, Mapping):
            raise ValueError("Supply a parameter mapping")
        if not isinstance(self.data_split, Mapping) or not self.data_split:
            raise ValueError("Declare the data split")
        object.__setattr__(self, "parameters", _freeze(self.parameters))
        object.__setattr__(self, "data_split", _freeze(self.data_split))
        if "replay" in self.data_split:
            window = self.data_split["replay"]
            if (
                not isinstance(window, tuple) or len(window) != 2
                or any(type(day) is not int for day in window) or window[0] >= window[1]
            ):
                raise ValueError("Declare replay as [first day, exclusive stop day]")
        expected = self._fingerprint()
        if self.content_hash != "" and self.content_hash != expected:
            raise ValueError("Hash mismatch. Use revise() to change a locked strategy")
        object.__setattr__(self, "content_hash", expected)

    def _fingerprint(self) -> str:
        return digest({
            f.name: getattr(self, f.name) for f in fields(self) if f.name != "content_hash"
        })

    def verify_hash(self) -> bool:
        try:
            return self.content_hash == self._fingerprint()
        except (TypeError, ValueError):
            return False

    def revise(self, **changes) -> "StrategySpec":
        """Create a child. Sibling proposals may share a version but have distinct hashes."""
        if not self.verify_hash():
            raise ValueError("Cannot revise a damaged spec")
        if changes.keys() & {"version", "parent_hash", "content_hash"}:
            raise ValueError("Lineage is assigned automatically")
        return replace(
            self, version=self.version + 1, parent_hash=self.content_hash,
            content_hash="", **changes
        )
