# H16 evidence map (2026-09-12, solo, model-locked 1.3)

Verdict: HONEST_ABANDON (Track 5 fails 3 terms; Track 4 watch also fails).

## Recon (frozen pre-backtest in brief.yaml)
- family=spy_ltrend window=298 signal=1[close_t > SMA_298(close) shifted 1 bar]
  (past-only), warmup 298 bars flat, T+1, W5 tiered equity costs, SPY twin,
  n=1910 bars 2019-01-02..2026-08-07 via evolve_real.load_csv lineage.
- Semantics pinned by READING evolve_real.py sig_spy_sma (L233-237) +
  spy_ltrend branch (L570-572); the loop in scripts/hunt_ltrend_H16.py is
  original code, not copied. NaN-init frame, every bar assigned, assert
  finite before backtest (nan_rate 0.0000, warmup_flat_bars=298).

## Dedup (READ ONLY; no registry/live writes by hand)
- docs/data/cycle*_eval* + cycle*_prereg*: zero hits for spy_ltrend; zero
  gated w298 combos (only raw evolve_real_history.jsonl ledger rows iters
  21056/21349/29425/42075 — ledger rows are NOT gated evals).
- strategies/ registry specs: zero spy_ltrend rows. hunts/: no spy_ltrend
  dir, no 298-window H-hunt. -> NOT a duplicate, proceeded.
- NOTE: spy_sma/298 (old REAL-4/4 paper rows) shares signal mechanics via
  the same code path but is a different family label under a retired gate,
  not a gatespec38 Track 5 eval — disclosed, not blocking.

## Metrics (mine; trust no prior number)
- sharpe 1.0730 / dd 0.1874 / oos 1.4317 / excess -96.62pp / tmin 0.6906 /
  trips 10 / trades 21 / perm 0.055 / boot 0.0 / n 1910.
- DSR: lineage 0.5639 / N1 0.9984 / N215 0.5639 / N383 0.4914 /
  gate(min) 0.4914.
- vs ledger intel (sharpe 1.095-1.101/dd 0.186-0.188/oos ~1.43/tmin 0.6895/
  trips 9-10/perm 0.05-0.055): dd/oos/tmin/trips/perm REPRODUCE; sharpe
  within 0.02-0.03; excess more negative under current W5 retail costs
  (-96.62 vs -90..-92pp). Same qualitative picture.

## Gates
- T5 high_exposure_momentum: sharpe PASS / dd PASS / oos PASS /
  excess FAIL(-96.62<+0.05) / dsr FAIL(0.4914<0.90) / tmin FAIL(0.6906<0.70).
  perm 0.055 FAIL / boot 0.0 PASS. L1 FAIL (excess). tracks_cleared [].
- T4 tail_risk_sentinel watch: sharpe/dd/oos/trips PASS, excess+dsr FAIL.
- WF-3 frozen: [1.3574, 0.3665, 1.4417] mean 1.0552 PASS (trend persists OOS
  but trails buy-hold by ~97pp in dollars — the absolute-return trap).
- CPCV-proxy 4blk/6paths returns-level, no embargo (disclosed):
  mean 1.0726 min 0.7121 frac>0 1.0.
- Regime guard (WARN only): covid -2.2229 / bear -1.5352 / bull23-24 +1.6293
  -> regime_warn True (stays long into crashes; disclosed, not a gate term).

## Records
- Brief: hunts/spy_ltrend/20260912-h16-ltrend/brief.yaml
- Candidate: .../candidates/spy_ltrend_h16.yaml (validate_spec 2-arg: True)
- Freeze: docs/data/cycle184_prereg_spy_ltrend.md (verify exit 0, pre-backtest)
- Eval: .../results/eval_spy_ltrend_h16.json (independent rerun byte-identical)
- BARE record: docs/data/cycle184_eval_spy_ltrend.json (HONEST_ABANDON) +
  run-logs/trials.jsonl mirror row + run-logs/discards.jsonl row.
- Registry: UNTOUCHED (record added no row; zero live). No fixture copy:
  nothing to promote (abandon). No live-file writes by hand.

## Disclosures vs H15 form
- Candidate spec freezes `verdict: PENDING_RECORD` (byte-final before
  freeze, never edited after — record/verify enforces hash); the verdict
  lives in the eval JSON + BARE record. H15 stamped verdict into the spec
  post-freeze; H16 does not.
- run-logs/* appends are the BARE record tool's own engine mirrors
  (gitignored), not hand writes.
