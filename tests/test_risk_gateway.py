from dataclasses import FrozenInstanceError, replace

import pytest

from rsi_framework.layer3_fast_rsi.risk_gateway import OrderRequest, RiskGateway


CONFIG = dict(
    max_order_size=4,
    max_order_notional=400,
    max_position_per_market=5,
    max_total_position=7,
    max_daily_loss=50,
    max_drawdown=75,
    max_orders_per_minute=5,
    price_collar=0.02,
    max_quote_age=3,
    heartbeat_timeout=10,
)
BUY = OrderRequest("SYN-A", "buy", 1, 100)


@pytest.fixture
def gateway():
    guard = RiskGateway(CONFIG)
    guard.heartbeat()
    guard.update_quote("SYN-A", 100, 0)
    return guard


def test_strategy_only_gets_submit_and_config_is_copied():
    config = CONFIG.copy()
    guard = RiskGateway(config)
    config["max_order_size"] = 999
    assert guard.limits.max_order_size == 4
    with pytest.raises(FrozenInstanceError):
        guard.limits.max_order_size = 999
    with pytest.raises(AttributeError):
        guard.limits = None
    assert not hasattr(guard.client, "reset")
    with pytest.raises(TypeError):
        guard.client.submit({"quantity": 1})


@pytest.mark.parametrize("changes", [
    {"side": "short"}, {"quantity": -1}, {"quantity": True}, {"price": float("nan")},
])
def test_malformed_request(changes):
    with pytest.raises(ValueError):
        replace(BUY, **changes)


def test_invalid_limits_fail_closed():
    with pytest.raises(ValueError):
        RiskGateway(dict(CONFIG, max_daily_loss=float("nan")))


@pytest.mark.parametrize(("order", "reason"), [
    (replace(BUY, quantity=5), "order size limit"),
    (replace(BUY, quantity=4, price=101), "order notional limit"),
    (replace(BUY, price=103), "price collar"),
    (replace(BUY, side="sell", price=97), "price collar"),
])
def test_log_and_denials(gateway, order, reason):
    submit = gateway.client.submit
    first = submit(BUY)
    snapshot = gateway.events
    denied = submit(order)
    assert first.allowed
    assert not denied.allowed and denied.reason == reason
    assert gateway.events == (first, denied)
    assert snapshot == (first,)
    with pytest.raises(FrozenInstanceError):
        denied.allowed = True


def test_market_limit_uses_projected_absolute_position(gateway):
    submit = gateway.client.submit
    short = replace(BUY, side="sell", quantity=4)
    assert submit(short).allowed
    assert submit(short).reason == "market position limit"
    assert submit(replace(BUY, quantity=4)).allowed


def test_total_position_is_gross_across_markets(gateway):
    gateway.update_quote("SYN-B", 100, 0)
    submit = gateway.client.submit
    assert submit(replace(BUY, quantity=4)).allowed
    sell = OrderRequest("SYN-B", "sell", 4, 100)
    assert submit(sell).reason == "total position limit"
    assert submit(replace(sell, quantity=3)).allowed


def test_rolling_minute_counts_approvals_only(gateway):
    submit = gateway.client.submit
    for _ in range(5):
        assert not submit(replace(BUY, quantity=6)).allowed
        assert submit(BUY).allowed
    sell = replace(BUY, side="sell")
    for now in (59, 60):
        gateway.advance(now)
        gateway.heartbeat()
        gateway.update_quote("SYN-A", 100, now)
        assert submit(sell).allowed == (now == 60)


def test_stale_quote_recovers_on_new_data(gateway):
    submit = gateway.client.submit
    assert submit(replace(BUY, market="SYN-B")).reason == "missing quote"
    gateway.advance(3)
    assert submit(BUY).allowed
    gateway.advance(4)
    assert submit(BUY).reason == "stale quote"
    gateway.update_quote("SYN-A", 100, 4)
    assert submit(BUY).allowed
    with pytest.raises(ValueError):
        gateway.update_quote("SYN-A", 100, 5)
    with pytest.raises(ValueError):
        gateway.advance(3)


def test_heartbeat_required_at_start_and_after_timeout():
    guard = RiskGateway(CONFIG)
    guard.update_quote("SYN-A", 100, 0)
    assert guard.client.submit(BUY).reason == "missing heartbeat"
    guard.heartbeat()
    guard.advance(10)
    guard.update_quote("SYN-A", 100, 10)
    assert guard.client.submit(BUY).reason == "missing heartbeat"
    guard.heartbeat()
    assert guard.client.submit(BUY).allowed


def test_manual_kill_requires_operator_reset(gateway):
    gateway.kill()
    gateway.heartbeat()
    gateway.new_day()
    assert gateway.client.submit(BUY).reason == "manual kill switch"
    gateway.reset()
    assert gateway.client.submit(BUY).allowed


def test_daily_loss_freezes_even_if_pnl_recovers_between_orders(gateway):
    gateway.update_pnl(-50)
    gateway.reset()
    assert gateway.client.submit(BUY).reason == "daily loss limit"
    gateway.update_pnl(0)
    assert gateway.client.submit(BUY).reason == "daily loss limit"
    gateway.reset()
    assert gateway.client.submit(BUY).allowed


def test_drawdown_tracks_high_water_across_days(gateway):
    gateway.update_pnl(120)
    gateway.update_pnl(80)
    gateway.new_day()
    gateway.update_pnl(-35)
    assert gateway.client.submit(BUY).reason == "drawdown limit"
    gateway.update_pnl(0)
    assert not gateway.client.submit(BUY).allowed
    gateway.reset()
    assert gateway.client.submit(BUY).allowed
