# BEAT-GATES Exhaustion Assessment (cycle 37, 2026-09-12)
Loop: LOOP_BEAT_GATES_v1 | Stop: 2 ACCEPTED | Status after 7 direct cycles (c30-c36): ACCEPTED 0/2.

## Scoreboard (fresh counts this cycle)
- Registry: 16 rows (7 ported, 9 inactive), 0 live, 0 paper-promoted. Safety: 0 live rows, no LIVE=True anywhere.
- Eval artifacts on disk: 37 HONEST_ABANDON + 2 ABANDON + 3 FAIL_L2 + 20 FAIL verdicts
  (+28 verdict-less intermediate/audit JSONs, 5 unparseable legacy files).
- Background evolve loop: alive, ~43,000+ iters, every recent trial honest-abandon (gate=no-track).
- Direct Hermes cycles c30-c36: 1 verification-kill + 6 new-family tests, 6 HONEST_ABANDONs, 0 ACCEPTED.
- Attempt tally: ~43k evolve trials + ~60 hunt/direct evals + 15 research briefs (2026-09-12) = full budget spent honestly, zero promotions.

## TABOO bank (kill mechanism each)
1. breadth_timing (c29): Sharpe 0.375 — no signal.
2. vol_regime overlay (c14): Sharpe 0.96/OOS 1.11 BUT excess -105 — timing-to-cash cannot beat buy-hold.
3. high_exposure_momentum: 7 abandons — concentration without edge.
4. tail_risk_sentinel: 5 abandons — hedge carry bleed.
5. factor_momentum_top3 (c30): recorded 1.27 IRREPRODUCIBLE (stale pre-overhaul claim, internally inconsistent); fresh 0.54/perm 0.82/WF fail.
6. multi_factor (Aug): not evaluable, missing plumbing.
7. wsb_sentiment_top3 (c31): 1.02 Sharpe/+465 excess BUT DD 50%/perm 0.44/WF fail.
8. wsb_sentiment_top3_vt (c32): fixed DD to 29%, 4 tracks cleared, perm 0.415/WF fail — perm wall STRUCTURAL to bull panels.
9. mom_ls_30stk (c33): 0.26 Sharpe, perm 0.50 — no edge; VALIDATED perm test as discriminating.
10. xasset_mom_top2 (c34): 0.84/+693 BUT DD 63%/OOS neg/perm 0.49.
11. stress_defensive_cond (c35): 4/5 gates (0.82/0.33/1.01/88) BUT excess -76/perm 0.84 — SPY-HUGGER NULL PROBLEM.
12. dist_pairs_top5 (c36): 0.27 Sharpe, flat after costs (pairs decay), perm 0.08.

## Meta-mechanisms discovered (the real output)
- L044 perm wall: long-only bull-panel nulls win ~40%+ of the time; overlays cannot fix it.
- L045 perm validated: reads 0.50 on edgeless null-immune books — prior 0.44s were TRUE negatives.
- L047 SPY-hugger null problem: books >85% near-SPY cannot pass perm; edge needs high active share.
- L042: preregs must pin code+data hashes (killed a stale 1.27 claim that would otherwise still look like a near-miss).

## 4/5 near-miss watchlist (paper observation ONLY, never live, re-test before any use)
- W1: wsb_sentiment_top3_vt (c32): 1.13/0.289/0.93/1406/+125, fails perm 0.415 + WF. Needs: regime where selection dispersion beats nulls (bear market) or wider universe.
- W2: stress_defensive_cond (c35): 0.82/0.329/1.01/88/-76, fails excess + perm 0.84. Needs: snapback-participation fix (faster re-risk) + active-share increase.
- Promotion condition for either: fresh prereg + ALL 5 gates + independent re-run. No exceptions.

## What would reopen the hunt (genuinely new inputs only)
1. Wider equity universe (small/mid-caps with panels — breaks bull-panel null symmetry).
2. New data: intraday bars, fundamentals (real D/E/ROE, not proxies), options IV surface.
3. New regimes: a bear-market year of fresh OOS data (best use of W1/W2).
4. NOT: more overlays, more thresholds, more mega-cap MOM variants (all TABOO).

## Recommendation
Loop STOP condition (2 ACCEPTED) not met, but family space on current data is exhausted.
Options for user: (a) keep loop on watchdog (evolve continues; new cycles only on new data), (b) formally CLOSE with LOOP_COMPLETE, (c) approve wider-universe data build as next work item. No auto-live ever; paper-only standing.
