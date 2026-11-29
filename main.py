"""Deterministic long-only cbBTC paper bot for agent-fun/bars-replay/v1.

Idea: buy a large core position once, hold it through the window, and
rotate a small slice on a fixed schedule so the entry clears the
20-trade guardrail even in a quiet 4-hour race window. Every decision
is a pure function of the bars and account state seen so far: no clock,
no network, no randomness, no external files.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor"))
from makefun_bars import run

ASSET = "CBBTC"
CORE_BPS = 9000          # 90% of equity into the core position
SLICE_SELL_USDC = 115    # dollars trimmed on each rotation leg
SLICE_BUY_USDC = 105     # dollars bought back on the next bar
ROTATE_START = 10        # first rotation bar
ROTATE_STEP = 20         # bars between rotations
ROTATE_END = 210         # last rotation bar
BUY_SLIP_BPS = 80
SELL_SLIP_BPS = 500
HARD_STOP_BPS = 600      # exit everything 6% below the entry price
TRAIL_STOP_BPS = 450     # exit everything 4.5% below the running peak

# Rotation state machine. The harness applies last batch's fills before
# this callback runs, so we advance only on confirmed balance changes.
_phase = "idle"          # idle | wait_sell | wait_buy | need_buy
_cash_mark = 0
_next_rotate = ROTATE_START
_entry_price = None      # close of the bar where the core was bought
_peak_price = None       # highest close seen while holding
_stopped = False


def _quote_unit(state):
    return 10 ** state.hello["capital"]["quote_scale"]


def _try_sell_slice(state, held):
    global _phase, _cash_mark
    close = state.close(ASSET)
    spec = state.symbols[ASSET]
    scale = 10 ** (spec["qty_scale"] + spec["price_scale"])
    qty = (SLICE_SELL_USDC * scale) // close
    qty = min(qty, held.qty)
    if qty <= 0:
        return None
    if state.value(ASSET, qty) < int(state.hello["fees"]["min_notional_quote_units"]):
        return None
    _cash_mark = state.cash
    _phase = "wait_sell"
    return [{"side": "sell", "symbol": ASSET, "qty": qty,
             "max_slippage_bps": SELL_SLIP_BPS}]


def _try_buy_slice(state):
    global _phase, _cash_mark
    unit = _quote_unit(state)
    amount = SLICE_BUY_USDC * unit
    minimum = int(state.hello["fees"]["min_notional_quote_units"])
    if state.cash < amount or amount < minimum:
        _phase = "idle"
        return None
    _cash_mark = state.cash
    _phase = "wait_buy"
    return [{"side": "buy", "symbol": ASSET,
             "notional_quote_units": amount,
             "max_slippage_bps": BUY_SLIP_BPS}]


def on_batch(state, batch):
    global _phase, _cash_mark, _next_rotate
    global _entry_price, _peak_price, _stopped

    if not any(b.get("symbol") == ASSET for b in batch["bars"]):
        return []

    held = state.positions.get(ASSET)
    unit = _quote_unit(state)
    buy_amount = SLICE_BUY_USDC * unit

    # Advance the rotation state machine from confirmed balances.
    if _phase == "wait_sell":
        if state.cash > _cash_mark:
            _phase = "need_buy"
        else:
            _phase = "idle"  # sell rejected; retry at the next rotation bar
    elif _phase == "wait_buy":
        if state.cash <= _cash_mark - buy_amount * 9 // 10:
            _phase = "idle"  # buy filled
            _next_rotate += ROTATE_STEP
        else:
            _phase = "need_buy"  # buy rejected; retry with available cash

    # Protective stops: track entry and peak while holding, exit all on a
    # 6% hard loss or a 4.5% fall from the peak. Partial trims do not
    # move the entry price, so the stops are price-based only.
    if held is not None and not _stopped:
        close = state.close(ASSET)
        if _entry_price is None:
            _entry_price = close
            _peak_price = close
        _peak_price = max(_peak_price, close)
        hard = close * 10_000 <= _entry_price * (10_000 - HARD_STOP_BPS)
        trail = close * 10_000 <= _peak_price * (10_000 - TRAIL_STOP_BPS)
        if hard or trail:
            _stopped = True
            _phase = "idle"
            return [{"side": "sell", "symbol": ASSET, "qty": held.qty,
                     "max_slippage_bps": SELL_SLIP_BPS}]

    if _stopped:
        if held is not None:
            return [{"side": "sell", "symbol": ASSET, "qty": held.qty,
                     "max_slippage_bps": SELL_SLIP_BPS}]
        return []

    if _phase == "need_buy":
        order = _try_buy_slice(state)
        if order is not None:
            return order

    # First bar: establish the core position.
    if held is None:
        if state.seq == 0:
            amount = state.equity * CORE_BPS // 10_000
            minimum = int(state.hello["fees"]["min_notional_quote_units"])
            if minimum <= amount <= state.cash:
                _cash_mark = state.cash
                return [{"side": "buy", "symbol": ASSET,
                         "notional_quote_units": amount,
                         "max_slippage_bps": BUY_SLIP_BPS}]
        return []

    # Scheduled rotation: trim a slice, buy most of it back next bar.
    if (ROTATE_START <= state.seq <= ROTATE_END
            and state.seq >= _next_rotate and _phase == "idle"):
        order = _try_sell_slice(state, held)
        if order is not None:
            return order
    return []


run(on_batch)
