"""Deterministic cbBTC paper bot for agent-fun/bars-replay/v1."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor"))
from makefun_bars import run

SYMBOL = "CBBTC"
INITIAL_BUY_BPS = 9000
ROTATE_SELL_USDC = 115
ROTATE_BUY_USDC = 105
FIRST_ROTATION_BAR = 10
ROTATION_EVERY_BARS = 20
LAST_ROTATION_BAR = 210
BUY_SLIPPAGE_BPS = 80
SELL_SLIPPAGE_BPS = 500
HARD_STOP_BPS = 600
TRAIL_STOP_BPS = 450

next_rotation_seq = FIRST_ROTATION_BAR
stage = None                 # None, sell_pending, buy_needed, buy_pending, stop_pending
cash_before_order = 0
stopped = False
entry_price = None
peak_price = None


def on_batch(state, batch):
    global next_rotation_seq, stage, cash_before_order, stopped, entry_price, peak_price

    fresh = any(b.get("symbol") == SYMBOL for b in batch["bars"])
    if not fresh:
        return []

    held = state.positions.get(SYMBOL)
    quote_unit = 10 ** state.hello["capital"]["quote_scale"]
    minimum = int(state.hello["fees"]["min_notional_quote_units"])
    buy_amount = ROTATE_BUY_USDC * quote_unit

    # The replay applies previous-bar fills before this callback. Advance the
    # small rotation state machine only from the resulting account balances.
    if stage == "sell_pending":
        if state.cash > cash_before_order:
            stage = "buy_needed"
        else:
            stage = None  # rejected sell: retry when the scheduled bar is reached
    elif stage == "buy_pending":
        if state.cash <= cash_before_order - buy_amount * 9 // 10:
            stage = None  # buy filled
            next_rotation_seq += ROTATION_EVERY_BARS
        else:
            stage = "buy_needed"  # rejected buy: retry with the available cash

    if held is not None and not stopped:
        close = state.close(SYMBOL)
        if entry_price is None:
            entry_price = close
            peak_price = close
        peak_price = max(peak_price or close, close)
        # Price-based stops are unaffected by partial trims/rebuys changing qty.
        hard_loss = close * 10_000 <= entry_price * (10_000 - HARD_STOP_BPS)
        trail_loss = close * 10_000 <= peak_price * (10_000 - TRAIL_STOP_BPS)
        if hard_loss or trail_loss:
            stopped = True
            stage = "stop_pending"
            return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                     "max_slippage_bps": SELL_SLIPPAGE_BPS}]

    if stage == "stop_pending" or stopped:
        if held is not None:
            return [{"side": "sell", "symbol": SYMBOL, "qty": held.qty,
                     "max_slippage_bps": SELL_SLIPPAGE_BPS}]
        return []

    if stage == "buy_needed":
        if state.cash >= buy_amount and buy_amount >= minimum:
            cash_before_order = state.cash
            stage = "buy_pending"
            return [{"side": "buy", "symbol": SYMBOL,
                     "notional_quote_units": buy_amount,
                     "max_slippage_bps": BUY_SLIPPAGE_BPS}]
        stage = None

    if held is None:
        if state.seq == 0:
            amount = state.equity * INITIAL_BUY_BPS // 10_000
            if minimum <= amount <= state.cash:
                cash_before_order = state.cash
                return [{"side": "buy", "symbol": SYMBOL,
                         "notional_quote_units": amount,
                         "max_slippage_bps": BUY_SLIPPAGE_BPS}]
        return []

    if (FIRST_ROTATION_BAR <= state.seq <= LAST_ROTATION_BAR and
            state.seq >= next_rotation_seq and stage is None):
        close = state.close(SYMBOL)
        spec = state.symbols[SYMBOL]
        qty = (ROTATE_SELL_USDC * (10 ** (spec["qty_scale"] + spec["price_scale"]))) // close
        qty = min(qty, held.qty)
        if qty > 0 and state.value(SYMBOL, qty) >= minimum:
            cash_before_order = state.cash
            stage = "sell_pending"
            return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                     "max_slippage_bps": SELL_SLIPPAGE_BPS}]
    return []


run(on_batch)
