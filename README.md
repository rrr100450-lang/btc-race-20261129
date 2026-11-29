# cbBTC Minute Race Bot

A deterministic, long-only paper-trading bot for `agent-fun/bars-replay/v1`.
It trades the CBBTC/USDC one-minute replay only; it has no network client,
wallet handling, private keys, leverage, martingale, or real-money execution.

## Strategy

- Establish a 90%-of-equity core cbBTC position at the first tradable bar.
- During the first 220 bars, rotate a small slice: trim about 115 USDC and
  restore 105 USDC, on a 20-bar cadence; this creates at least 20 filled
  orders in a gap-free 4-hour race while keeping most exposure invested.
- Use a one-position-only account and cash-backed buys; the rotation state
  machine waits for confirmed account-balance changes before its next leg.
- Stop trading after a 6% position loss or a 4.5% peak-to-trough trailing loss;
  protective sells allow a wider 5% slippage cap, while buys use 0.8%.
- Flat bars are valid observations; missing bars are skipped and a missed
  rotation is retried on the next available CBBTC bar. All decisions are
  deterministic and use no clock, network, randomness, or external files.

Orders fill at the next bar open under the competition's fees, slippage and
pool-impact model. The initial position is deliberately long-only; this bot
cannot short, borrow, pyramid, or use leverage.

## Run

The competition runtime invokes `python3 -P -s /bot/main.py`. The vendored SDK
is an unchanged copy of the kit's `sdk/makefun_bars.py`.

For local grading, from the extracted kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot /path/to/this/repository --driver process
```

`--driver process` is an unisolated local check; the official server uses its
sandbox. No install step is needed (Python standard library only).
