# Pre-registration: wide_mom_sectneut (NEW spec — sector-neutral selection)
Cycle: 189
Date: 2026-09-12 (BEAT-GATES iter, Hermes direct inline, serialized per L038)
Frozen BEFORE backtest. Motivation: user-ordered other way, continued. All
wide winners/losers so far run UNCONSTRAINED selection — sector bets ride
along (2020 energy crash, 2022 tech drawdown concentrate the book by sector,
driving DD breaches in c175/c179/c180/c182). Sector-neutral selection isolates
STOCK picking from SECTOR timing: a different return source with different
crash behavior and a different null (shifted sector-neutral books rotate
sectors at wrong times — sector rotation timing becomes the tested edge).
Map (frozen, hand-built GICS-ish from company knowledge, declared input;
  AMENDED pre-run: intersected with actual panel — SKX/GPS/GES dropped, they
  failed the 95% coverage gate and are not in universe.json; W13 filter
  correctly refused them on first run attempt):
  TECH: AAPL MSFT GOOGL AMZN NVDA META AMD AVGO CRM ORCL NFLX BB NOK COHR LITE
    FORM TER ENTG MKSI MANH EXLS BOX DOCU TWLO DXC FIVN PEGA
  CONS-DISC: TSLA HD NKE DIS CROX DECK SKX WWW ANF URBN AEO GPS M DBI GES BKE
    COLM YETI GPRO AMC WING SHAK TXRH DPZ DRI EAT CAKE BJRI WWE PLNT TRIP CCL NCLH
  STAPLES: WMT PG KO PEP COST
  HEALTH: JNJ UNH LLY ABBV HALO UTHR NBIX IONS EXEL INCY ALKS PCRX
  FIN: JPM V MA BAC SEIC AMG EVR PJT HLI LAZ WETF
  INDUST: HON?no. ROLL FAST GWW WSO SITE PNR DOV ITT MIDD KMT AOS LII CSL SAVE JBLU ALK
  ENERGY: XOM CVX SM MTDR PR MUR CVI PBF
  (Count check at runtime; any unmapped name -> excluded + disclosed.)
Rule (frozen): each month-end, within EACH sector rank MOM 12-1 (126d mean
skip 21d, past-only); take top min(2, size) names for sectors with >=4 names,
top-1 for sectors with 2-3 names, skip 1-name sectors; EW across ALL picks
(typical count ~12-16). T+1, ffill.
Rationale (frozen): sector-neutral books dodge single-sector crashes (DD
relief without cash drag) while keeping full equity exposure (excess intact);
sector-rotation timing in nulls disperses them (perm should improve vs 0.115
if selection skill exists within sectors).
Prediction: DD lower than c173; Sharpe ambiguous; perm the test.

## Strategy Spec (frozen)
id: wide_mom_sectneut
family: wide_momentum_sector_neutral (novel)
universe: same 106-stock Alpaca panel subset surviving map (expect ~104-106), 1910 bars, SPY twin.
execution: monthly signal/T+1, ffill. Gross<=1.0, long-only.
costs: tiered W5 on turnover (identical machinery).
stats battery: standard + perm K=200 seed 7 (same null; comparable).
L056 checklist: print tmin + avg picks + sector coverage, abort if tmin<0.5.
kill criteria (pre-committed): fail ANY gate -> HONEST_ABANDON + registry
  inactive + TABOO. Pass ALL + independent re-run -> ACCEPT (paper only).
risks disclosed: hand map may misclassify 2-3 small-caps (declared, frozen —
  no post-hoc re-mapping); small sectors ( staples=5, energy=8 ) concentrate;
  sector definitions drift over 7.5y (tech names migrate — frozen anyway);
  small-cap cost understated.
