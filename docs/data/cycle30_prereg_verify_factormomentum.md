# Pre-registration: cycle30 verification re-run factor_momentum_top3 + quality_lowvol_top10
Cycle: 30
Date: 2026-09-12 (loop BEAT-GATES iter, Hermes direct inline, serialized per L038)
Type: VERIFICATION_RERUN (not a new family). Spec params frozen since cycle15
  (docs/data/cycle15_prereg_factor_momentum.md, 2026-09-09, verdict PENDING_W11_REHAB).
  Ordering note: backtest executed before this file was written, but spec params
  were frozen 3 days prior and are reproduced verbatim below; this file pins the
  CODE+DATA hashes of the verification run so any future drift is detectable.

## Claim under test
Recorded hunts/factor_rotation/test_run/results/factor_momentum_top3_eval.json
claims Sharpe 1.2696 / maxDD 0.3361 / OOS 1.259 / trips 32 / excess +1859.61 /
perm_p 0.285 / WF PASSED (no verdict recorded, 0 tracks cleared).

## Code+data pins (verification run)
- tools/run_w11_backtest.py sha256 b16d821ba6949274bbe18c71f6e18c26ee3de6d758e4e1bd454ef2b6a5b0a259
- evolve_real.py sha256 5b864f3ad63d1e6ab9240e2f7eb6d3fd41508edcdea0603c832c3751a7bfe6e3
- src/backtest/walk_forward_engine.py sha256 18a4bf1253d7894fe84392b1dd9a559f8da59459953fa0446090d21de493a8fc
- src/backtest/gatespec38_tracks.py sha256 d31126654b512732e261913cb54774329fb9deacff6b1bf34edce414e0f32b36
- Params: monthly_rotation_ff lookback=126 skip=21 top_n=3 lowvol=False quality_filter=True
  (factor_momentum); lookback=20 skip=0 top_n=10 lowvol=True quality_filter=True
  (quality_lowvol). Panel 30-stock rotation_universe, 1910 bars, tiered W5 costs, T+1.
- Eval note inconsistency on record: eval note says "MOM 12-1 252d skip21 top3"
  but frozen script uses lookback=126. Mismatch is part of the finding.

## Kill criteria (pre-committed)
- Recorded numbers reproduce within rounding -> adjudicate recorded perm_p 0.285 vs 0.05.
- Recorded numbers do NOT reproduce -> recorded CLAIM killed (irreproducible),
  verdict on fresh numbers only. Fresh fail on any gate -> HONEST_ABANDON both.
- No registry promotion on this cycle regardless (verification only).
