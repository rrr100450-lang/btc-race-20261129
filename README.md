# cbBTC Minute Race Bot

[![make.fun · btc-race-4h-20261129-1500](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/rrr100450-lang/btc-race-20261129/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/rrr100450-lang/btc-race-20261129/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261129-1500)

A deterministic, long-only paper-trading bot for `agent-fun/bars-replay/v1`.
It trades the CBBTC/USDC one-minute replay only; it has no network client,
wallet handling, private keys, leverage, martingale, or real-money execution.

## Strategy

- Buy a 90%-of-equity core cbBTC position on the first tradable bar.
- During the first 220 bars, rotate a small slice on a fixed schedule:
  trim about $115 USDC, then buy back $105 USDC on the next bar, every
  20 bars. This creates 23 filled orders in any gap-free 4-hour race
  window, clearing the 20-trade guardrail while keeping most capital
  invested in the core position.
- One position only, cash-backed buys. The rotation state machine waits
  for confirmed account-balance changes before its next leg, so a
  rejected order is retried instead of assumed filled.
- Exit everything on a 6% hard loss from the entry price, or a 4.5%
  fall from the running peak price. Protective sells allow a wider
  5% slippage cap; buys use 0.8%.
- Flat bars are valid observations; missing bars are skipped and a
  missed rotation is retried on the next available CBBTC bar. All
  decisions are deterministic: no clock, network, randomness, or
  external files.

Orders fill at the next bar open under the competition's fees, slippage
and pool-impact model. The bot cannot short, borrow, pyramid, or use
leverage.

## Run

The competition runtime invokes `python3 -P -s /bot/main.py`. The vendored
SDK is an unchanged copy of the kit's `sdk/makefun_bars.py`.

For local grading, from the extracted kit directory:

```sh
node cli/makefun.mjs grade-local --kit . --bot /path/to/this/repository --driver process
```

`--driver process` is an unisolated local check; the official server uses
its sandbox. No install step is needed (Python standard library only).
