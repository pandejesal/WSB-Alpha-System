# DH1 breadth/divergence evidence (20260912)

Builder: `scripts/feature_hunt_DH1.py`. Local panel only, no network, no registry writes.

## Coverage
- Panel: 498 symbols x 1910 SPY sessions (2019-01-02 -> 2026-08-07). 501 files on
  disk; `^VIX` excluded from equity breadth; `instruments.csv`/`missing.csv` skipped.
- Output `breadth_features_20260912.csv`: 1909 rows x 7 cols
  (adv_dec_spread, pct_above_50d, dispersion, spy_minus_median, n_stocks,
  spy_ret_1d, spy_fwd_5d).
- n_stocks median 498 / min 457. Feature NaN rate 0.0000 (all four);
  spy_fwd_5d NaN 0.0026 (last-5-day tail only, expected).
- Calendar guard: crypto weekend bars excluded by restricting to the SPY session
  calendar BEFORE return computation (first version NaN-dropped all 416 Mondays).

## Permutation sanity (Spearman IC vs SPY fwd-5d log-ret, 999 circular shifts)
- adv_dec_spread: IC=-0.031 p=0.180 (noise-consistent)
- pct_above_50d: IC=-0.120 p=0.019 (contrarian: crowded breadth -> weak 5d fwd)
- dispersion: IC=+0.070 p=0.033 (high cross-sectional vol -> positive 5d drift)
- spy_minus_median: IC=-0.036 p=0.113 (noise-consistent)

## Reading (honest, features-only)
Two of four features reject the pure-noise null at p<0.05 under autocorrelation-
preserving circular shifts. Effect sizes are small (|IC| 0.07-0.12) and this is
NOT a strategy claim: no backtest, no DSR, no walk-forward. Next step for a
strategy worker: pre-register pct_above_50d-contrarian / dispersion-breakout and
run the full perm + DSR wall.
