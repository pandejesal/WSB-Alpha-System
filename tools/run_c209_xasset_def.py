"""Cycle209: SPY/QQQ/BTC/GLD/TLT MOM top-2 on 2021+ window (prereg cycle209)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

ASSETS = ["SPY", "QQQ", "BTC", "GLD", "TLT"]
CRYPTO = {"BTC"}
LOOK, SKIP, TOPN = 126, 21, 2
spy_full = load_csv('SPY')['close']
uni = {}
for t in ASSETS:
    uni[t] = load_csv(t)['close']
prices = pd.DataFrame(uni).dropna()
prices = prices.loc['2021-01-04':]
print('panel bars:', len(prices), 'names:', len(prices.columns), str(prices.index.min().date()))
spy = prices['SPY']
rets = prices.pct_change()

months = first_trading_day_of_month(prices.index)
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist())
for m in months:
    hist = rets.loc[:m].iloc[-(LOOK + SKIP):-SKIP]
    if len(hist) < 20:
        continue
    mom = hist.mean().dropna()
    if len(mom) < TOPN:
        continue
    picks = list(mom.sort_values(ascending=False).head(TOPN).index)
    w.loc[m, picks] = 1.0 / len(picks)
w = w.shift(1).fillna(0.0)
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)
tmin_chk = float((w.abs().sum(axis=1) > 1e-9).mean())
print('tmin:', round(tmin_chk, 4))
assert tmin_chk >= 0.5, 'L056 tmin abort'

port = (w * rets).sum(axis=1)
ceq = _tiered_cost_bps(spy, 'xasset_defensive').reindex(port.index).fillna(7.5) / 10000
cbtc = _tiered_cost_bps(prices['BTC'], 'btc_vol').reindex(port.index).fillna(17.5) / 10000
print('cost sanity: eq=%.2f btc=%.2f' % (ceq.median() * 10000, cbtc.median() * 10000))
assert cbtc.median() > ceq.median()
to = w.diff().abs()
to.iloc[0] = w.iloc[0].abs()
teq = to[[c for c in prices.columns if c not in CRYPTO]].sum(axis=1)
tbt = to[[c for c in prices.columns if c in CRYPTO]].sum(axis=1)
port_net = port - teq * ceq - tbt * cbtc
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
ceq_v, cbtc_v = ceq.values, cbtc.values
eq_i = [prices.columns.get_loc(c) for c in prices.columns if c not in CRYPTO]
bt_i = [prices.columns.get_loc(c) for c in prices.columns if c in CRYPTO]
idx = port.index
for _ in range(K):
    shift = int(rng.integers(1, len(port)))
    ps = np.roll(wv, shift, axis=0)
    tn = pd.Series((ps * vals).sum(axis=1), index=idx)
    dto = np.abs(np.diff(ps, axis=0, prepend=ps[:1]))
    tn = tn - pd.Series(dto[:, eq_i].sum(axis=1) * ceq_v + dto[:, bt_i].sum(axis=1) * cbtc_v, index=idx)
    if safe_sharpe(tn) >= sharpe:
        wins += 1
perm_p = wins / K
boot_p = stationary_bootstrap_p(np.asarray(port_net.values, dtype=float))
wf = WalkForwardValidator(train_window_days=252, test_window_days=63)
wf_res = wf.validate(pd.DataFrame({'ret': port_net}), lambda d: safe_sharpe(d['ret']) if 'ret' in d else 0.0)

metrics = {
    'sharpe': sharpe, 'cagr': cagr((1 + port_net).cumprod()), 'max_dd': dd,
    'oos': oos, 'trips': trips, 'trades': trips * 2, 'excess': round(excess, 2),
    'tmin': round(tmin, 4), 'n_bars': n,
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'lookback': LOOK, 'skip': SKIP, 'top_n': TOPN, 'assets': ASSETS},
}
print('XASSET_DEF_TOP2 CYCLE209:')
print(json.dumps(metrics, indent=2))
out = {'family': 'xasset_defensive', 'id': 'xasset_def_top2', 'cycle': 209,
       'parent': 'xasset_mom_top2 (cycle34, no defense)',
       'pre_registration_ref': 'docs/data/cycle209_prereg_xasset_def.md',
       'code_sha16': hashlib.sha256(open('tools/run_c209_xasset_def.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca 5-asset, 2021-01-04..2026-08-07 (~1400 bars)',
       'paper_only': True, 'cost_model': 'tiered W5 per-leg T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle209_eval_xasset_def.json', 'w') as f:
    json.dump(out, f, indent=2)
