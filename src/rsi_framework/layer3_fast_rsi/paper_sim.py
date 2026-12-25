"""Replay one order per independent synthetic tape. All costs are per contract."""

from collections.abc import Iterable
from dataclasses import KW_ONLY, dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class Book:
    ts: float
    bid: float
    ask: float
    market: str = "SYN-A"

    def __post_init__(self):
        if not isfinite(self.ts) or not 0 < self.bid <= self.ask < float("inf"):
            raise ValueError("Invalid snapshot")

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


@dataclass(frozen=True, slots=True)
class Trade:
    ts: float
    price: float
    quantity: int
    market: str = "SYN-A"

    def __post_init__(self):
        if not isfinite(self.ts) or not 0 < self.price < float("inf"):
            raise ValueError("Invalid print")
        if type(self.quantity) is not int or self.quantity <= 0:
            raise ValueError("Trade quantity must be a positive integer")


@dataclass(frozen=True, slots=True)
class FillReport:
    """Signed markout is per contract before fees. PnL is marked to the later mid."""

    filled: int
    price: float | None
    fees: float
    markout: float | None
    pnl: float


def _direction(side: str, quantity: int, book: Book, later: Book) -> int:
    if side not in ("buy", "sell") or type(quantity) is not int or quantity <= 0:
        raise ValueError("Expected buy or sell and a positive integer quantity")
    if later.market != book.market or later.ts <= book.ts:
        raise ValueError("Mark at a later snapshot of the same market")
    return 1 if side == "buy" else -1


@dataclass(frozen=True, slots=True)
class PaperSim:
    fee_per_contract: float
    slippage: float
    _: KW_ONLY
    touch_fill: bool = False  # Optimistic comparison only.

    def __post_init__(self):
        for cost in (self.fee_per_contract, self.slippage):
            if not isfinite(cost) or cost < 0:
                raise ValueError("Costs must be finite and nonnegative")
        if type(self.touch_fill) is not bool:
            raise ValueError("touch_fill must be a boolean")

    def _mark(self, direction: int, filled: int, price: float, later: Book) -> FillReport:
        if not filled:
            return FillReport(0, None, 0.0, None, 0.0)
        markout = direction * (later.mid - price)
        fees = filled * self.fee_per_contract
        return FillReport(filled, price, fees, markout, filled * markout - fees)

    def passive(
        self, side: str, quantity: int, limit: float, book: Book,
        trades: Iterable[Trade], later_book: Book, *, queue_ahead: int = 0,
    ) -> FillReport:
        """Only eligible volume eats the queue. All partial fills pay the limit."""
        direction = _direction(side, quantity, book, later_book)
        if type(queue_ahead) is not int or queue_ahead < 0:
            raise ValueError("Queue ahead must be a nonnegative integer")
        if not isfinite(limit) or limit <= 0:
            raise ValueError("Invalid limit price")
        if (side == "buy" and limit >= book.ask) or (side == "sell" and limit <= book.bid):
            raise ValueError("A marketable order cannot rest passively")

        volume = 0
        for trade in trades:
            if trade.market != book.market or not book.ts < trade.ts < later_book.ts:
                continue
            through = direction * (limit - trade.price) > 0
            if through or (self.touch_fill and trade.price == limit):
                volume += trade.quantity
        filled = min(quantity, max(0, volume - queue_ahead))
        return self._mark(direction, filled, limit, later_book)

    def aggressive(
        self, side: str, quantity: int, book: Book, later_book: Book,
    ) -> FillReport:
        """Assume sufficient depth. Cross to the far side and pay slippage."""
        direction = _direction(side, quantity, book, later_book)
        price = (book.ask if direction == 1 else book.bid) + direction * self.slippage
        if price <= 0 or not isfinite(price):
            raise ValueError("Invalid execution price after slippage")
        return self._mark(direction, quantity, price, later_book)
