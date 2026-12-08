# BEAT-GATES Exhaustion Reaffirmed v2 — WITH post-c182 campaign (cycle 215, 2026-09-23, assessment-only)

Supersedes cycle182 reaffirmation (which stopped at c182). Loop stop (2 ACCEPTED) unmet: ACCEPTED 0/2.
This cycle ran NO new backtest: no genuinely new data/universe exists on this host (daily Alpaca
OHLCV only; no intraday, no real fundamentals, no options IV, no international panel), and the
TABOO bank (L044–L048, L051–L088) forbids further daily-panel variants. Per the standing rule, an
assessment-only stop memo is the honest output — not another MOM variant.

## Scoreboard (verified by independent rerun this cycle, 2026-09-23)

- Registry: 71 rows, 0 live, 0 ACCEPTED (rerun `json.load` count this session; was 27 at c182).
- Standing bests unchanged since c182:
  - `sector_mom_top2` (c213): 1.318/0.322/1.575/30/+650/perm 0.09/WF PASSED/5 tracks — sole-fail perm.
  - `attention_vt_ext16` (c206): 1.007/0.266/1.31/1419/+246/perm 0.02/DSR 0.88 — sole-fail WF 1.667.
- Prereg-before-backtest proof (file mtimes, UTC): c213 prereg 06:37:02 → eval 06:39:28;
  c214 prereg 06:43:12 → eval 06:46:08 (2026-09-13). Discipline holds on the closest cycles.
- Strict-framework rescore performed this session (`hunt_gate_evaluator.py` on c213 + c206 evals):
  both fail closed on MISSING strict fields (oos_tstat, perm_n, CPCV-signal+purge/embargo,
  cost_haircut) — consistent with registry `strict-2026-09-22` notes, NOT a new verdict.
  Caveat recorded: legacy evals store OOS under key `oos`, so the strict G3 read shows 0.0 on a
  key-mapping technicality; native-gate OOS values (1.575 / 1.31) are unaffected.
- Post-c182 campaign additions (all HONEST_ABANDON, registry inactive, TABOO'd in L061–L088):
  daily/monthly mean-reversion, defensive, factor composite, donchian, sector-neutral, value,
  kelly-sizing, congress-mimic, regime-conditional, barbell, overnight/intraday slices + composite,
  neglected/attention volume tails, attention-VT (closest ever), slow-attention, MOM-VT, mid/small
  exclusion, 2016+ extended windows (MOM + attention-VT), CLV micro-content, xasset-def, halfbase
  structural blend, sector rotation + extended (new standing best by proximity, perm 0.09 stable
  across windows), rotation H27–H31 high-exposure (6/7 lenient, sole-fail perm 0.07–0.105).
- Safety: `LIVE_TRADING_ENABLED` unset (verified this session), `config/ops_state.yaml` = `off`
  (verified), no `evolve_real.py` process alive (verified via process list; lock file
  `docs/data/evolve_real.lock` holds stale PID 33776 — no loop started, single-writer rule intact).
- Tests: `tests/test_cpcv_gate.py` 3/3 passed on independent rerun this session. No `.py` files
  touched, so ruff/bandit scope is vacuous (nothing to lint).

## 4/5+ watchlist (paper observation ONLY; promotion needs fresh prereg + all gates + re-run)

- W1 `sector_mom_top2` (c213/c214): sole-fail perm 0.09, window-stable. Needs fresh bear-market
  OOS year or wider universe v2 to break the 0.09 null floor.
- W2 `attention_vt_ext16` (c206): sole-fail WF 1.667 (improved 1.98→1.67 with window extension).
  Needs quarter-consistency fix that survives smoothing-failure lesson (L079/L081).
- W3 `wide_mom_top10` (c173): sole-fail perm 0.115 (4 identical readings across base/gate variants).
- W4 `wsb_sentiment_top3_vt` (c32): perm 0.415. Needs regime change. W5 `stress_defensive_cond`
  (c35): excess/perm fail. Needs snapback fix + active share.

## Reopen criteria (unchanged, stricter post-c214)

1. Wider universe v2: international equities or 300+ US names (new null regime).
2. New data: intraday bars, real fundamentals, options IV surface.
3. Fresh bear-market OOS year (best use of W1/W2).
4. NOT: more daily-panel MOM variants (30+ tested, sector-mom unbeaten at 0.09), more overlays,
   more thresholds, more sizing wrappers (L069/L080 closed).

## Recommendation (unchanged from c37/c182, strengthened by 30+ further abandons)

Watchdog monitoring continues (cheap incremental scans); new backtest cycles ONLY on reopen inputs.
User decision: watchdog (default) / CLOSE the loop with LOOP_COMPLETE / approve universe-v2 build.
No auto-live ever; paper-only standing. No promotion; no registry write this cycle (nothing earned it).
