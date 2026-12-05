# Cycle 216: Next-Candidate Research After the Residual-Reversal Kill

**Date:** 2026-12-05
**Inputs:** `geminiweb` (Hydrogen, grounded), `aistudio` (Gemini 4 Neon, grounded), `agycli` (plan mode, repo-reading)
**Status:** Research only. No strategy written, no pre-registration, no trial-ledger entry.

---

## Why this document exists

`residual_liquidity_reversal` was killed by the pre-freeze mechanism check
(`docs/data/cycle216_mechanism_check_residual_reversal.md`): +12.91 bps vs a 19 bps
round-trip cost, non-overlapping t = +0.38. Three independent systems were asked for the
next candidate under the same constraints.

## Convergent answer on all four proposed candidates

All three systems independently reached the same ranking and the same two kills.

| Candidate | Verdict | Reason |
|---|---|---|
| (a) Overnight/intraday decomposition | **Dead** | Already tested here: `cycle195_eval_overnight_mom.json`, `cycle196_eval_intraday_mom.json`, `cycle197_eval_slice_composite.json` — all three `HONEST_ABANDON`. Also structurally broken: a `T-1` close signal filled at `T` open cannot isolate the overnight leg, because an open-to-open hold absorbs a full intraday session first. |
| (b) High-vol short-horizon reversal | **Dead** | This *is* the killed candidate. Avramov-Chordia-Goyal (2006) conclude in their own abstract that contrarian profits are smaller than transaction costs. `cycle183` is the second data point: `perm_p = 0.04` (real bounce) but `sharpe 0.49`, `oos 0.30`, `max_dd 0.60` on 105%/day turnover. |
| (c) PEAD + quality screen | **Dead** | `strategies/us_pead_quality_top5.yaml` already exists at `gates_passed: "0/5"`, `verdict: PENDING`. PEAD in large caps has been statistically indistinguishable from zero since ~2006 (Martineau 2022). Quality cannot be computed from OHLCV — no point-in-time fundamentals on this host. |
| (d) Vol-scaled multi-asset trend | **Only survivor on cost and beta** | Gross edge per trend episode is 8–20x the 19 bps toll, and correlation to SPY is genuinely low. But see below. |

## The critical finding: (d) was already tried, and it failed on the gate, not the economics

`agycli` read the repo and found `hunts/xasset/20260912-h33-xasset/` — a 5-ETF
(`SPY/TLT/GLD/HYG/UUP`) 200d-SMA + inverse-vol trend book, always-invested. I verified every
number it cited:

| Metric | Value |
|---|---|
| sharpe | 1.158 |
| oos_sharpe | 1.802 |
| max_dd | 0.096 |
| **perm_p** | **0.17 — FAIL** |
| **excess** | **−153.74% — FAIL** |
| dsr | 0.6531 |
| trips / trades | 12 |
| cpcv_mean / cpcv_min | 1.146 / 0.686 |
| **verdict** | **HONEST_ABANDON** |

So candidate (d) is not a fresh idea — it is a **re-run of a documented failure**. Two
structural problems, both visible in its own metrics:

1. `zero_pass_fallback: "equal_weight_all_5"` makes it always-invested, so in a
   downtrend it is long everything rather than in cash. That is what produced
   `covid_sharpe -0.717` and `bear_sharpe -0.0003` alongside `bull_sharpe 2.244`. The
   trend filter is not doing risk reduction.
2. `perm_p = 0.17` on a circular-shift null — the same drift-inheriting-null problem
   documented five times in `HUNT_MEGA_PROMPT.md` §4.
3. `trips = 12` fails the ≥50-trade bar outright.

A cash-preserving variant (flat when the trend is negative, rather than falling back to
equal-weight) is a *different* strategy and was never tested. That is the only honest
version of (d) left, and it is worth a mechanism check.

## Unanimous structural verdict: no candidate can pass this gate

All three systems independently said the same thing, which is worth stating plainly rather
than burying:

> **Nothing in the daily-bar, long-only, unlevered, liquid space can plausibly clear 19 bps
> round-trip AND reach OOS Sharpe ≈ 2.0.**

The gate arithmetic (`t ≥ 3.0` over 573 bars ⇒ OOS Sharpe ≥ 1.99) was calibrated from
Harvey-Liu-Zhu (2016), whose `t ≥ 3.0` hurdle assumes 30–50 year academic samples — where
`t = 3.0` corresponds to Sharpe ≈ 0.45–0.55, **not** 2.0. Applying it to a 2.27-year window
raises the required Sharpe roughly fourfold.

`aistudio` quantified the pass probability for a strategy with a *genuinely good* true net
Sharpe of 0.80: **≈3.6%**. For an institutional-grade true Sharpe of 1.20: **≈11.7%**.

By Grinold's Fundamental Law (`IR ≈ IC × BR × TC`), the constraint box clamps all three
levers simultaneously:
- 19 bps round-trip kills daily/weekly **breadth** (`BR`)
- long-only + no leverage cuts **transfer coefficient** (`TC`) to ~0.30–0.50, because in a
  560-name panel the average weight is ~18 bps and a negative forecast can only be
  underweighted to 0%
- liquid large-cap daily OHLCV is the lowest-**IC** dataset in modern markets

The repo's own record — 216 cycles, 0 accepted — is the mathematical consequence of these
bounds, not bad luck.

## The multiple-testing trap, stated explicitly

Eleven candidates have now been run against the same 573-bar OOS window. Continuing to
iterate single signals until one clears `t ≥ 3.0` will select a data-mined fluke or an
accidental 2024–2026 regime beta bet (overweighting gold / AI / BTC), not a true Sharpe-2.0
edge. This is the concrete risk in continuing to hunt without fixing the gate.

## Structural changes that would make the problem solvable

Ranked by impact, from all three sources:

1. **Fix the incoherent G3 + G6 gate pair.** Either evaluate `oos_tstat` over a pooled
   8–10 year OOS/CPCV horizon (where `t = 3.0` means Sharpe ≈ 0.95–1.05) or lower the
   573-bar hurdle to `t ≥ 2.0` (Sharpe ≥ 1.33). Separately, redefine G6 `excess` as
   beta-adjusted alpha or Sharpe excess rather than raw cumulative return vs SPY — the
   current form mathematically requires an unlevered risk-managed book to out-compound a
   bull market, which is incoherent.
2. **Allow shorting or at least a beta hedge.** Largest single unlock: removes the SPY beta
   trap, restores `TC` toward 0.85+, and recovers the crisis-alpha short leg.
3. **Fix the cost model.** A flat 9.5 bps/side is 3–10x the live execution cost for
   SPY/TLT/GLD and S&P mega-caps (Frazzini-Israel-Moskowitz 2018; Alpaca-scale ETF auction
   fills are typically 1–4 bps/side). The flat charge blinds the pipeline to every 2–10 day
   signal that would survive live execution.
4. **Portfolio-level gating.** Real shops reach Sharpe 1.5–2.0 by combining 5–8 weakly
   correlated sleeves at true Sharpe ~0.7–0.9 each (`0.8 × √5 ≈ 1.79`), not by demanding one
   daily long-only signal hit 2.0 solo.
5. **Use the unused Benzinga news data.** All three sources flagged it as the highest-value
   untapped input and it is absent from the 11 failed strategies: 11+ years of timestamped
   headlines back to Jan 2015, 200 req/min, free tier. Ke-Kelly-Xiu (2019/2021) and
   Lopez-Lira-Tang (2023) report strong predictability, but both concentrate in small caps
   and negative news — so realistic long-only large-cap net IR compresses to ~0.4–0.8.

## Recommendation

**Do not run another hunt cycle against the current gate.** Running a 12th candidate into an
unpassable gate produces documentation, not information, and each run adds to the
multiple-testing burden that the gate exists to correct for.

Two things are worth doing instead, in order:

1. **Escalate the G3/G6 calibration question to the operator.** This is the blocking item.
   It costs no data and no code. SPY itself fails G3 strict (1.34 vs a required 1.99), which
   is sufficient evidence the gate is miscalibrated rather than the strategies being weak.
2. **Run the one honest untested variant of (d):** a cash-preserving multi-asset trend book
   (flat in downtrends, no equal-weight fallback), as a cheap mechanism check only. The
   always-invested version already failed at `perm_p = 0.17`; whether the cash-preserving
   version fixes the `covid_sharpe -0.717` and `bear_sharpe -0.0003` regime holes is a real
   question with a real answer, and it takes minutes rather than a hunt cycle.

If the operator declines to amend the gate, the correct outcome for this repo is to stop
hunting, keep `LIVE_TRADING_ENABLED=False`, and report that the strategy-search problem is
not solvable inside the current constraint box. That is a legitimate and useful conclusion,
and it is what the evidence supports.
