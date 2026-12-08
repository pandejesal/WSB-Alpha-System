"""Cycle35: stress-conditional defensive rotation (prereg cycle35)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "JPM", "V", "JNJ", "WMT", "MA", "PG", "UNH", "XOM", "HD", "DIS", "BAC", "CVX", "KO", "PEP", "COST", "AVGO", "LLY", "ABBV", "NKE", "CRM", "ORCL", "NFLX", "AMD"]
STRESS_DD, RVWIN, TOPN = 0.10, 20, 5
spy_c = load_csv('SPY')['close']
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
spy = spy_c.reindex(prices.index)
rets = prices.pct_change()
spy_r_all = spy.pct_change()

roll_max = spy.rolling(60).max().shift(1)  # past-only: uses closes up to t-1
stress = (spy / roll_max - 1) < -STRESS_DD
stress = stress.fillna(False)

rv20 = rets.rolling(RVWIN).std().shift(1)  # past-only vol ranks
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist() + ['SPY'])
for i, dt in enumerate(prices.index):
    if stress.loc[dt]:
        vols = rv20.loc[dt].dropna()
        if len(vols) >= TOPN:
            picks = list(vols.sort_values().head(TOPN).index)
            w.loc[dt, picks] = 1.0 / len(picks)
        else:
            w.loc[dt, 'SPY'] = 1.0
    else:
        w.loc[dt, 'SPY'] = 1.0
w = w.shift(1).fillna(0.0)  # T+1
w = w.ffill().fillna(0.0)

all_rets = pd.concat([rets, spy_r_all.rename('SPY')], axis=1).reindex(w.index).fillna(0)
port = (w * all_rets).sum(axis=1)
turnover = w.diff().abs().sum(axis=1)
turnover.iloc[0] = w.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'stress_conditional').reindex(port.index).fillna(5) / 10000
port_net = port - turnover * cost
spy_r = spy_r_all.fillna(0).reindex(port.index).fillna(0)
excess = float((1 + port_net).prod() - (1 + spy_r).prod()) * 100
sharpe = safe_sharpe(port_net)
oos = safe_sharpe(port_net.iloc[int(len(port_net) * 0.7):])
tmin = float((w.abs().sum(axis=1) > 1e-9).mean())
dd = max_dd((1 + port_net).cumprod())
trips = int((w.diff().abs().sum(axis=1) > 1e-9).sum())
n = len(port_net)
dsr_30 = recompute_dsr(n, sharpe, 30)
stress_frac = float(stress.mean())

wv = w.values
vals = all_rets.values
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
    'tmin': round(tmin, 4), 'n_bars': n, 'stress_frac': round(stress_frac, 4),
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'stress_dd': STRESS_DD, 'rv_window': RVWIN, 'top_n': TOPN},
}
print('STRESS_DEFENSIVE_COND CYCLE35:')
print(json.dumps(metrics, indent=2))
out = {'family': 'stress_conditional', 'id': 'stress_defensive_cond', 'cycle': 35,
       'pre_registration_ref': 'docs/data/cycle35_prereg_stress_defensive.md',
       'code_sha16': hashlib.sha256(open('tools/run_c35_stress_def.py', 'rb').read()).hexdigest()[:16],
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle35_eval_stress_defensive.json', 'w') as f:
    json.dump(out, f, indent=2)
