"""Same-day risk controls. Only the supervisor owns the clock, feed and PnL.

Give the strategy just gateway.client. This mock models the process boundary
in one interpreter, so it provides no isolation against hostile Python code.
Approved orders count as immediate fills for position and rate limits.
"""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from math import isfinite


def _number(value: float) -> bool:
    return type(value) in (int, float) and isfinite(value)


def _positive_int(value: int) -> bool:
    return type(value) is int and value > 0


@dataclass(frozen=True, slots=True)
class Limits:
    max_order_size: int
    max_order_notional: float
    max_position_per_market: int
    max_total_position: int  # Gross contracts across markets
    max_daily_loss: float
    max_drawdown: float
    max_orders_per_minute: int
    price_collar: float  # Fraction of mid
    max_quote_age: float  # Seconds
    heartbeat_timeout: float  # Seconds

    def __post_init__(self):
        counts = (
            self.max_order_size, self.max_position_per_market,
            self.max_total_position, self.max_orders_per_minute,
        )
        if not all(map(_positive_int, counts)):
            raise ValueError("contract and order limits must be positive integers")
        amounts = (
            self.max_order_notional, self.max_daily_loss,
            self.max_drawdown, self.heartbeat_timeout,
        )
        if not all(_number(x) and x > 0 for x in amounts):
            raise ValueError("amounts and heartbeat timeout must be finite and positive")
        if not _number(self.price_collar) or not 0 <= self.price_collar <= 1:
            raise ValueError("price collar must be a fraction between zero and one")
        if not _number(self.max_quote_age) or self.max_quote_age < 0:
            raise ValueError("invalid quote age")


@dataclass(frozen=True, slots=True)
class OrderRequest:
    market: str
    side: str
    quantity: int
    price: float

    def __post_init__(self):
        if not isinstance(self.market, str) or not self.market.strip():
            raise ValueError("missing market")
        if self.side not in ("buy", "sell") or not _positive_int(self.quantity):
            raise ValueError("expected buy or sell and positive whole contracts")
        if not _number(self.price) or self.price <= 0:
            raise ValueError("invalid price")


@dataclass(frozen=True, slots=True)
class Decision:
    time: float
    order: OrderRequest
    allowed: bool
    reason: str


@dataclass(frozen=True, slots=True)
class OrderClient:
    submit: Callable[[OrderRequest], Decision]


class RiskGateway:
    def __init__(self, config: dict):
        self._limits = Limits(**config)
        self.client = OrderClient(self.submit)
        self._events: list[Decision] = []
        self._positions: dict[str, int] = {}
        self._quotes: dict[str, tuple[float, float]] = {}
        self._accepted: deque[float] = deque()
        self._now = 0.0
        self._last_heartbeat: float | None = None
        self._daily_pnl = self._previous_days = self._high_water = 0.0
        self._freeze: str | None = None
        self._killed = False

    @property
    def limits(self) -> Limits:
        return self._limits

    @property
    def events(self) -> tuple[Decision, ...]:
        return tuple(self._events)

    def advance(self, now: float) -> None:
        if not _number(now) or now < self._now:
            raise ValueError("expected monotonic seconds")
        self._now = now

    def heartbeat(self) -> None:
        self._last_heartbeat = self._now

    def update_quote(self, market: str, mid: float, quote_ts: float) -> None:
        if not _number(mid) or mid <= 0:
            raise ValueError("invalid mid")
        if not _number(quote_ts) or quote_ts > self._now:
            raise ValueError("invalid or future quote time")
        self._quotes[market] = mid, quote_ts

    def kill(self) -> None:
        self._killed = True

    def reset(self) -> None:
        """Explicit operator reset. Active loss limits still apply."""
        self._killed = False
        self._freeze = None
        self.update_pnl(self._daily_pnl)

    def update_pnl(self, daily_pnl: float) -> None:
        """Mark cumulative PnL for today. A breach latches even after recovery."""
        if not _number(daily_pnl):
            raise ValueError("invalid daily PnL")
        self._daily_pnl = daily_pnl
        equity = self._previous_days + daily_pnl
        self._high_water = max(self._high_water, equity)
        if daily_pnl <= -self.limits.max_daily_loss:
            self._freeze = "daily loss limit"
        elif self._high_water - equity >= self.limits.max_drawdown:
            self._freeze = "drawdown limit"

    def new_day(self) -> None:
        """Roll the daily counter forward while retaining high water and stops."""
        self._previous_days += self._daily_pnl
        self.update_pnl(0.0)

    def submit(self, order: OrderRequest) -> Decision:
        if type(order) is not OrderRequest:
            raise TypeError("expected an OrderRequest")
        position = self._positions.get(order.market, 0)
        projected = position + (order.quantity if order.side == "buy" else -order.quantity)
        denial = self._check(order, projected)
        if denial is None:
            self._accepted.append(self._now)
            self._positions[order.market] = projected
        decision = Decision(self._now, order, denial is None, denial or "within limits")
        self._events.append(decision)
        return decision

    def _check(self, order: OrderRequest, projected: int) -> str | None:
        limits = self.limits
        if self._killed:
            return "manual kill switch"
        if self._freeze:
            return self._freeze
        last = self._last_heartbeat
        if last is None or self._now - last >= limits.heartbeat_timeout:
            return "missing heartbeat"
        if order.market not in self._quotes:
            return "missing quote"
        mid, ts = self._quotes[order.market]
        if self._now - ts > limits.max_quote_age:
            return "stale quote"
        if order.quantity > limits.max_order_size:
            return "order size limit"
        if order.quantity * order.price > limits.max_order_notional:
            return "order notional limit"
        if abs(order.price - mid) > limits.price_collar * mid:
            return "price collar"
        if abs(projected) > limits.max_position_per_market:
            return "market position limit"
        other = sum(abs(q) for market, q in self._positions.items() if market != order.market)
        if other + abs(projected) > limits.max_total_position:
            return "total position limit"
        while self._accepted and self._accepted[0] <= self._now - 60:
            self._accepted.popleft()
        if len(self._accepted) >= limits.max_orders_per_minute:
            return "order rate limit"
        return None
