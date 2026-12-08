"""Cycle214: sector-momentum top-2 on extended 2016+ window (prereg cycle214)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

SECTORS = {
    "TECH": ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "AMD", "AVGO", "CRM", "ORCL", "NFLX", "BB", "NOK", "COHR", "LITE", "FORM", "TER", "ENTG", "MKSI", "MANH", "EXLS", "BOX", "DOCU", "TWLO", "DXC", "FIVN", "PEGA"],
    "CONSD": ["TSLA", "HD", "NKE", "DIS", "CROX", "DECK", "WWW", "ANF", "URBN", "AEO", "M", "DBI", "BKE", "COLM", "YETI", "GPRO", "AMC", "WING", "SHAK", "TXRH", "DPZ", "DRI", "EAT", "CAKE", "BJRI", "WWE", "PLNT", "TRIP", "CCL", "NCLH"],
    "STAP": ["WMT", "PG", "KO", "PEP", "COST"],
    "HEALTH": ["JNJ", "UNH", "LLY", "ABBV", "HALO", "UTHR", "NBIX", "IONS", "EXEL", "INCY", "ALKS", "PCRX"],
    "FIN": ["JPM", "V", "MA", "BAC", "SEIC", "AMG", "EVR", "PJT", "HLI", "LAZ", "WETF"],
    "INDUS": ["ROLL", "FAST", "GWW", "WSO", "SITE", "PNR", "DOV", "ITT", "MIDD", "KMT", "AOS", "LII", "CSL", "SAVE", "JBLU", "ALK"],
    "ENER": ["XOM", "CVX", "SM", "MTDR", "PR", "MUR", "CVI", "PBF"],
}
LOOK, SKIP, TOPS = 126, 21, 2
EXT = {}
for t in [x for v in SECTORS.values() for x in v]:
    try:
        d = load_csv(t)
        if str(d.index.min().date()) <= '2016-03-01' and len(d) >= 2400:
            EXT[t] = True
    except OSError:
        pass
for s in SECTORS:
    before = len(SECTORS[s])
    SECTORS[s] = [t for t in SECTORS[s] if t in EXT]
    print(s, before, '->', len(SECTORS[s]))
PANEL = [t for v in SECTORS.values() for t in v]
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
print('panel bars:', len(prices), 'names:', len(prices.columns), str(prices.index.min().date()))
assert len(prices) > 2400, 'L084 extended-window bars check'
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()

months = first_trading_day_of_month(prices.index)
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist())
for m in months:
    hist = rets.loc[:m].iloc[-(LOOK + SKIP):-SKIP]
    if len(hist) < 20:
        continue
    mom = hist.mean().dropna()
    secscore = {}
    for s, names in SECTORS.items():
        avail = [c for c in names if c in mom.index]
        if len(avail) < 2:
            continue
        secscore[s] = mom[avail].mean()
    if len(secscore) < TOPS:
        continue
    top = sorted(secscore, key=secscore.get, reverse=True)[:TOPS]
    picks = [c for s in top for c in SECTORS[s] if c in mom.index]
    w.loc[m, picks] = 1.0 / len(picks)
w = w.shift(1).fillna(0.0)
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)
tmin_chk = float((w.abs().sum(axis=1) > 1e-9).mean())
print('tmin:', round(tmin_chk, 4))
assert tmin_chk >= 0.5, 'L056 tmin abort'

port = (w * rets).sum(axis=1)
turnover = w.diff().abs().sum(axis=1)
turnover.iloc[0] = w.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'sector_rotation').reindex(port.index).fillna(5) / 10000
port_net = port - turnover * cost
spy_r = spy.pct_change().fillna(0).reindex(port.index).fillna(0)
excess = float((1 + port_net).prod() - (1 + spy_r).prod()) * 100
sharpe = safe_sharpe(port_net)
oos = safe_sharpe(port_net.iloc[int(len(port_net) * 0.7):])
tmin = float((w.abs().sum(axis=1) > 1e-9).mean())
dd = max_dd((1 + port_net).cumprod())
trips = int((w.diff().abs().sum(axis=1) > 1e-9).sum())
n = len(port_net)
dsr_30 = recompute_dsr(n, sharpe, 30)

vals = rets.fillna(0).values
wv = w.values
rng = np.random.default_rng(7)
wins = 0
K = 200
pcost = cost.values
idx = port.index
for _ in range(K):
    shift = int(rng.integers(1, len(port)))
    ps = np.roll(wv, shift, axis=0)
    tn = pd.Series((ps * vals).sum(axis=1), index=idx)
    tn = tn - pd.Series(np.abs(np.diff(ps, axis=0, prepend=ps[:1])).sum(axis=1), index=idx) * pd.Series(pcost, index=idx)
    if safe_sharpe(tn) >= sharpe:
        wins += 1
perm_p = wins / K
boot_p = stationary_bootstrap_p(np.asarray(port_net.values, dtype=float))
wf = WalkForwardValidator(train_window_days=252, test_window_days=63)
wf_res = wf.validate(pd.DataFrame({'ret': port_net}), lambda d: safe_sharpe(d['ret']) if 'ret' in d else 0.0)

metrics = {
    'sharpe': sharpe, 'cagr': cagr((1 + port_net).cumprod()), 'max_dd': dd,
    'oos': oos, 'trips': trips, 'trades': trips * 2, 'excess': round(excess, 2),
    'tmin': round(tmin, 4), 'n_bars': n, 'names': len(prices.columns),
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'lookback': LOOK, 'skip': SKIP, 'top_sectors': TOPS, 'window': '2016+'},
}
print('SECTOR_MOM_TOP2_EXT16 CYCLE214:')
print(json.dumps(metrics, indent=2))
out = {'family': 'sector_rotation_extended', 'id': 'sector_mom_top2_ext16', 'cycle': 214,
       'parent': 'sector_mom_top2 (cycle213, sole-fail perm 0.09)',
       'pre_registration_ref': 'docs/data/cycle214_prereg_sector_mom_ext16.md',
       'code_sha16': hashlib.sha256(open('tools/run_c214_sector_mom_ext16.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca extended-window sector names, 2016-01-04..2026-08-07',
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle214_eval_sector_mom_ext16.json', 'w') as f:
    json.dump(out, f, indent=2)
