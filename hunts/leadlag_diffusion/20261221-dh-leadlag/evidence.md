# Data hunt 20261221-dh-leadlag: leader-to-follower return diffusion

**VERDICT: FALSIFIED** (no statistically detectable lead-lag diffusion at the
frozen horizons; the 10d/21d point estimates are positive but indistinguishable
from the circular-shift null).

Hunt id: `20261221-dh-leadlag` · Seed: `20261221` · No registry writes, no
network, no changes outside this directory.

---

## Hypothesis

> A stock's forward 21-day excess return is positively predicted by its
> designated leader's past 5-day return, after neutralizing the follower's own
> 5-day momentum, cross-sectionally among liquid US equities.

Mechanism story: information diffuses from a highly co-moving "leader" into a
follower with a lag, so the leader's recent move should carry information about
the follower's next move beyond the follower's own recent momentum.

## Frozen method (fixed before looking at results)

1. **Universe.** Tickers from `config/universe.json` with ETF/fund symbols
   removed (`QQQ, GLD, TLT, AGG, ...`), present in the local OHLCV panel with
   >= 1000 bars on SPY's session calendar, then restricted to the complete-case
   panel from 2018-01-02 (needed for a constant cross-section in the
   circular-shift null).
2. **Leader assignment.** For stock *s* at date *t*: among the other stocks,
   the one with the highest Pearson correlation of daily log returns over the
   trailing 252 sessions ending *t-1*. Recomputed on the first trading day of
   every month; mapping held fixed within the month; ties break by alphabetical
   ticker. Only strictly past data is used (asserted in code).
3. **Signal.** `leader_ret5` = leader's 5-session log return ending *t*,
   ranked **within deciles of the follower's own 5-session log return**
   (`own_ret5`), normalised to [0, 1]. By construction the residual signal is
   orthogonal to self-momentum.
4. **Outcome.** Follower log return from `open(t+1)` to `close(t+h)` minus
   SPY's same-window return. Headline `h = 21`; robustness `h = 5, 10`.
5. **Statistics.** Daily cross-sectional Spearman IC of residual signal vs
   forward excess return; mean IC; plain t; Newey-West t (lag = h,
   Bartlett weights); circular-shift null on signal dates (999 shifts, kept at
   least `2h` sessions from zero so overlapping windows do not contaminate the
   null), empirical two-sided p = `(1 + #{|null| >= |obs|}) / 1000`; decile
   top-minus-bottom spread of forward excess return (NW t, lag = h).
6. **Look-ahead controls.** Correlation window end < rebalance date; signal
   uses data <= t; returns start at `open(t+1)`. Each is asserted in code and
   re-proven in `test_pit_leadlag.py`.

## Universe size

| Step | Count |
|---|---|
| `config/universe.json` tickers | 110 |
| non-ETF names present in `ohlcv/` | 106 |
| of those, >= 1000 aligned bars | 106 (all) |
| complete-case panel from 2018-01-02 (**used**) | **104** (dropped `DOCU`, `YETI`, listed too late) |

SPY is used only as benchmark. Calendar: 2016-01-04 .. 2026-08-07. The full
563-ticker panel was **not** used for leader search; per the brief's universe
rule the bounded `config/universe.json` panel was used instead, so the full
563x563 correlation problem never arises.

Leader quality over the 91 monthly rebalances (2019-02-01 .. 2026-08-03):
mean best correlation 0.639 (median 0.631, range 0.528-0.780), 57.7 unique
leaders per rebalance out of 104 stocks. Examples: `ABBV<-JNJ`,
`BAC<-JPM`, `AMZN<-GOOGL`, `AVGO<-NVDA` - sector-consistent, as expected.

## Results (headline)

Evaluation windows start 2019-02-01 (first rebalance with a full 252-session past
window) and end `last_date - h`.

| h (days) | n days | mean IC (resid) | t plain | t NW | circ p | null mean / sd | hit rate IC>0 | top-minus-bottom | spread t NW |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 1884 | +0.00136 | 0.46 | 0.30 | 0.770 | +0.0004 / 0.0048 | 0.503 | +0.0005 | 0.52 |
| 10 | 1879 | +0.00496 | 1.74 | 1.00 | 0.326 | +0.0003 / 0.0050 | 0.527 | +0.0033 | 1.84 |
| **21** | **1868** | **+0.00439** | **1.57** | **0.77** | **0.361** | +0.0008 / 0.0048 | 0.507 | +0.0061 | 1.45 |

Context ICs on the same days (raw, no orthogonalisation):

| h | leader_ret5 raw IC (t NW) | own_ret5 raw IC (t NW) |
|---|---|---|
| 5 | -0.0055 (-0.78) | -0.0111 (-1.38) |
| 10 | +0.0004 (0.05) | -0.0037 (-0.43) |
| 21 | +0.0009 (0.10) | +0.0019 (0.23) |

Year-by-year mean IC (`ic_by_year.csv`) flips sign repeatedly, e.g. 21d:
2019 -0.037, 2020 +0.024, 2021 +0.025, 2022 -0.008, 2023 +0.016, 2024 +0.005,
2025 +0.008, 2026 -0.006. No stable regime.

## Verdict rule and verdict

Mechanical mapping applied to the h=21 headline row:

- `VERIFIED_LEAD` iff mean IC > 0 **and** `p_circ < 0.05` **and** `t_NW >= 2`
- `WEAK` iff mean IC > 0 and (`p_circ < 0.10` or `t_NW >= 1.5`)
- `FALSIFIED` otherwise

h=21 gives mean IC +0.0044, p=0.361, t_NW=0.77 -> **FALSIFIED**. A 95% interval
from the NW standard error (`se = mean / t_NW = 0.0057`) is about
[-0.007, +0.016]: the data cannot rule out a modest positive effect, but there
is no evidence for one, and the 5d result is essentially zero. The 10d/21d
spread t-stats (1.84 / 1.45) are also below any reasonable bar.

## Sanity / power controls (machinery check, not part of the hypothesis)

- Contemporaneous `leader_ret5` vs follower `own_ret5` rank IC = **+0.389** -
  leader returns are correctly aligned to the follower's own 5-day window.
- Known short-term reversal control: `own_ret5` vs 5d forward excess IC =
  **-0.0146** (t NW -2.14, t plain -3.51) - the forward-return alignment and
  IC machinery detect a real, known effect.
- `test_ic_machinery_detects_injected_signal` injects a synthetic predictive
  signal and recovers it against the shift null; `test_assign_leaders_recovers_
  synthetic_driver` recovers a synthetic driver as leader and checks the
  alphabetical tie-break.

So the null result is not a plumbing failure: the same code detects genuine
signals elsewhere.

## Look-ahead controls

`test_pit_leadlag.py` (12 tests, all passing, ~55 s):

1. Truncating all history at 2021-06-30 leaves signals on overlapping dates
   bit-for-bit identical.
2. Replacing all prices after 2021-06-30 with seeded 25%-vol noise leaves past
   signals bit-for-bit identical.
3. Every correlation window ends before its rebalance date; no mapping exists
   before the first rebalance; no stock is its own leader.
4. Forward returns equal `log(close(t+h)/open(t+1))` minus SPY's same-window
   return (and differ from a `close(t)` entry).
5. Two rebuilds on the same data are bit-for-bit equal; the shift null is
   seeded and reproducible.

## Known limitations

- **Bounded universe.** 104 names from `config/universe.json`, a mix of mega
  caps and small caps, not the full 563-ticker panel; leader search is
  confined to this set. Results may not generalise to a broader panel.
- **Survivorship.** The local OHLCV panel only contains symbols still listed;
  the complete-case filter is a further (mild) survivor selection.
- **Monthly leader refresh.** Leader links are recomputed monthly, so intra-
  month leader changes are missed; this is a deliberate compute bound.
- **Overlapping windows.** Daily ICs use 21-day overlapping returns; the
  effective independent sample is ~90 windows, which is why NW t and the shift
  null matter. The shift null is conservative for shifts >= 2h but the p-value
  has 0.001 granularity.
- **Multiple horizons.** Three horizons were reported; no multiple-testing
  correction was applied, and all are reported honestly.
- **No costs.** This is a feature test, not a strategy; no transaction costs,
  borrow, or capacity are modelled.
- **5-session leader return is coarse.** Faster (1-2 day) diffusion, if any,
  is not tested - horizons were frozen in advance.

## Reproduction

```powershell
cd hunts\leadlag_diffusion\20261221-dh-leadlag
C:\Users\DELL\anaconda3\python.exe build_leadlag_features.py
C:\Users\DELL\anaconda3\python.exe -m pytest test_pit_leadlag.py -q
```

Runtime ~85 s for the build, ~55 s for the tests.

## Files

| File | Content |
|---|---|
| `build_leadlag_features.py` | frozen method, asserts PIT, writes all outputs |
| `leadlag_features.csv` | 196,456 rows: date, ticker, leader, leader_corr, leader_ret5, own_ret5, own_mom_decile, resid_signal, fwd_excess_{5,10,21}d |
| `ic_results.csv` | IC table above (all columns) |
| `ic_by_year.csv` | mean IC per horizon per calendar year |
| `rebalance_log.csv` | 91 rebalances: window start/end, mean best corr, unique leaders |
| `run_metadata.json` | universe counts, dates, seed, feature-file SHA-256 |
| `test_pit_leadlag.py` | 12 PIT / determinism / power tests |
