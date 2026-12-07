"""Cycle187: wide Turtle-S1 Donchian breakout participation (prereg cycle187)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = [t for t in json.load(open('config/universe.json'))['tickers'] if t != 'QQQ']
ENTRY, EXIT = 20, 10
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
print('panel bars:', len(prices), 'names:', len(prices.columns))
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()
hi = prices.shift(1).rolling(ENTRY).max()
lo = prices.shift(1).rolling(EXIT).min()

on = pd.DataFrame(False, index=prices.index, columns=prices.columns.tolist())
state = {c: False for c in prices.columns.tolist()}
for i, dt in enumerate(prices.index):
    if i < ENTRY + 1:
        continue
    prow, hrow, lrow = prices.loc[dt], hi.loc[dt], lo.loc[dt]
    for c in prices.columns.tolist():
        if not state[c] and prow[c] > hrow[c]:
            state[c] = True
        elif state[c] and prow[c] < lrow[c]:
            state[c] = False
        on.loc[dt, c] = state[c]
non = (~on).all(axis=1)
w = on.div(on.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
w.loc[non, :] = 0.0
w['SPY'] = 0.0
w.loc[non, 'SPY'] = 1.0
print('days all-flat (SPY fallback):', int(non.sum()), '| avg names ON:', round(float(on.sum(axis=1).mean()), 1))
w = w.shift(1).fillna(0.0)  # T+1
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)
tmin_chk = float((w.abs().sum(axis=1) > 1e-9).mean())
print('tmin:', round(tmin_chk, 4))
assert tmin_chk >= 0.5, 'L056 tmin abort'

all_rets = pd.concat([rets, spy.pct_change().rename('SPY')], axis=1).reindex(w.index).fillna(0)
port = (w * all_rets).sum(axis=1)
turnover = w.diff().abs().sum(axis=1)
turnover.iloc[0] = w.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'wide_donchian').reindex(port.index).fillna(5) / 10000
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

vals = all_rets.values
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
    'params': {'entry': ENTRY, 'exit': EXIT, 'fallback': 'SPY'},
}
print('WIDE_DONCHIAN_BREAK CYCLE187:')
print(json.dumps(metrics, indent=2))
out = {'family': 'wide_donchian', 'id': 'wide_donchian_break', 'cycle': 187,
       'parent': 'none (new entry species; btc_donchian only in background gene pool)',
       'pre_registration_ref': 'docs/data/cycle187_prereg_wide_donchian.md',
       'code_sha16': hashlib.sha256(open('tools/run_c187_wide_donchian.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca 106-stock (QQQ excluded), 1910 bars',
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle187_eval_wide_donchian.json', 'w') as f:
    json.dump(out, f, indent=2)
