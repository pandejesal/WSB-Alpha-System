# H23 disclosures (honest-record appendices, no frozen bytes touched)

1. Freeze filename: `preregister.py freeze` names docs by FAMILY, so the actual
   freeze doc is `docs/data/cycle191_prereg_high_exposure_momentum.md` (verify
   passes, exit 0). The candidate YAML's `pre_registration_ref` string names
   the aspirational `cycle191_prereg_persist_h23.md`; that file does not exist.
   The YAML was restored to exact frozen bytes after a cosmetic edit caused a
   hash mismatch (verify failed closed, then passed after restore). Record:
   `docs/data/cycle191_eval_high_exposure_momentum.json` = HONEST_ABANDON.
2. Warmup impurity (disclosed, past-only): the 2019-12-31 reselection uses a
   truncated ~231-bar formation (fewer than 273 bars available) — still
   strictly past-only, no lookahead. Pre-freeze trips-check counted only the 6
   year-slots with full >=273-bar history (2020-2025); lineage reports
   trips=12/trades=12 (rotation-family hardcode convention).
3. Registry untouched (READ ONLY, engine-owned). Paper-only. No live files
   written. Scope: hunts/persistence/20260912-h23-persist/,
   scripts/hunt_persist_H23.py, docs/data/ freeze+record only.
