from datetime import date

import pytest

from rsi_framework.layer3_fast_rsi.paper_sim import Book, PaperSim, Trade
from rsi_framework.layer3_fast_rsi.postmortem import LossReview


BOOK = Book(10, 99, 101)
LATER = Book(20, 97, 99)
SIM = PaperSim(fee_per_contract=0.10, slippage=0.25)


@pytest.mark.parametrize("side, limit", [("buy", 99), ("sell", 101)])
def test_touch_fills_only_in_comparison_mode(side, limit):
    tape = [Trade(11, limit, 2)]
    conservative = SIM.passive(side, 2, limit, BOOK, tape, LATER)
    naive = PaperSim(0.10, 0.25, touch_fill=True)
    optimistic = naive.passive(side, 2, limit, BOOK, tape, LATER)
    assert conservative.filled == conservative.fees == conservative.pnl == 0
    assert conservative.price is conservative.markout is None
    assert optimistic.filled == 2
    assert optimistic.fees == pytest.approx(0.20)


def test_queue_partial_fills_and_adverse_selection():
    tape = [Trade(11, 99, 50), Trade(12, 98, 3), Trade(13, 97, 2)]
    report = SIM.passive("buy", 4, 99, BOOK, tape, LATER, queue_ahead=3)
    assert report.filled == 2
    assert report.price == 99
    assert report.markout == -1
    assert report.fees == pytest.approx(0.20)
    assert report.pnl == pytest.approx(-2.20)


def test_sell_requires_higher_print_and_caps_fill_at_order_size():
    tape = [Trade(11, 100, 9), Trade(12, 102, 5)]
    assert SIM.passive("sell", 2, 101, BOOK, tape[:1], LATER).filled == 0
    report = SIM.passive("sell", 2, 101, BOOK, tape, LATER)
    assert report.filled == 2
    assert report.markout == 3
    assert report.pnl == pytest.approx(5.80)


def test_prints_must_match_market_and_fall_between_order_and_mark():
    tape = [Trade(10, 98, 1), Trade(15, 98, 1, "SYN-B"), Trade(20, 98, 1)]
    assert SIM.passive("buy", 1, 99, BOOK, tape, LATER).filled == 0


def test_aggressive_round_trip_pays_full_spread_two_slippages_and_two_fees():
    unchanged = Book(20, 99, 101)
    buy = SIM.aggressive("buy", 2, BOOK, unchanged)
    sell = SIM.aggressive("sell", 2, BOOK, unchanged)
    assert (buy.price, sell.price) == (101.25, 98.75)
    assert buy.pnl + sell.pnl == pytest.approx(-2 * (2 + 2 * 0.25 + 2 * 0.10))


@pytest.mark.parametrize("later", [BOOK, Book(20, 97, 99, "SYN-B")])
def test_rejects_invalid_mark(later):
    with pytest.raises(ValueError, match="later snapshot"):
        SIM.aggressive("buy", 1, BOOK, later)


def test_cannot_price_a_crossing_order_as_passive():
    with pytest.raises(ValueError, match="marketable"):
        SIM.passive("buy", 1, 101, BOOK, [Trade(11, 98, 1)], LATER)


def test_cannot_skip_the_queue_with_a_negative_size():
    with pytest.raises(ValueError, match="Queue"):
        SIM.passive("buy", 1, 99, BOOK, [], LATER, queue_ahead=-1)


def test_harness_loss_routes_to_a_guard():
    review = LossReview(
        date(2026, 1, 1), "SYN-A", -1, "harness",
        "Order used a stale quote", "Check quote age on submission",
    )
    assert "deterministic guard" in review.route
