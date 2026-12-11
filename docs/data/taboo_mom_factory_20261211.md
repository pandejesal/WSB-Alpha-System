# TABOO: wide_mom_top10 descendant factory (retired 2026-12-11)

Status: ABANDONED family policy. No new `wide_mom_top10` (cycle173)
descendants — parameter, filter, sizing, sector-neutrality, gating, or
rebalance-frequency variants — may be preregistered on the current
106-stock Alpaca panel (2019-2026). A descendant requires genuinely new
data (fundamentals / intraday / options), a wider or international
universe, or a fresh bear-market OOS year, per the reopen criteria in
`cycle37_exhaustion_assessment.md` and `cycle215_exhaustion_reaffirmed_v2.md`,
plus its own frozen preregistration.

## Evidence

- Parent: `wide_mom_top10` (cycle173): Sharpe 1.226, maxDD 0.324, OOS 1.08,
  excess +1327pp vs SPY, WF PASSED — sole fail permutation p=0.115
  (`docs/data/cycle173_eval_wide_mom.json`).
- 17 direct descendants tested, none beat the parent on Sharpe and perm
  while holding the other gates: cycles 174 (quality filter), 175 (top-5),
  176 (Sharpe-rank), 177 (fast63), 178 (absolute gate), 179 (weekly),
  180 (overlap cohorts), 181 (z-threshold), 182 (3-sleeve ensemble),
  189 (sector-neutral), 191 (Kelly), 194 (barbell), 197 (slice composite),
  202 (vol-target), 203 (mid/small-only), 205 (extended 2016+ window),
  210 (50% SPY base).
- Best child perm: ext16 0.10, which breaches maxDD 0.385. `halfbase_mom50`
  (c210) reproduces the parent exactly (Sharpe 1.226 / perm 0.115).
- The only MOM improvement came from a different aggregation —
  `sector_mom_top2` (c213, perm 0.09) — which also fails perm on this panel
  (confirmed identical on the 2016+ window, c214). Sector MOM is therefore
  TABOO here too.
- Registry census (2026-12-11, after gates backfill): 71 rows, 0 active,
  63 HONEST_ABANDON; 27/50 evaluated rows share the MOM12-1 signal in some
  wrapper. Gate-failure histogram: perm fails 46/50, WF sole-fails only the
  two `attention_vt` rows.

## Rule

1. Any future MOM12-1 proposal on this panel/data must cite a reopen
   criterion above and freeze a new preregistration before any backtest.
2. Variant tweaks of cycle173 (lookback, skip, top_n, filters, overlays,
   sizing, rebalance frequency, base-blend) are zombie retries
   (HUNT_PROTOCOL.md section 9, zombie_guard=true).
3. The sanctioned fundamentals path is the separate PEAD-SUE preregistration
   (point-in-time EDGAR earnings surprise) — a different mechanism, data,
   and null regime, not a MOM descendant.
