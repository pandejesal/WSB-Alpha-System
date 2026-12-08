"""Cycle194: 80/20 barbell W1-MOM + RSI2-reversal (prereg cycle194)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = [t for t in json.load(open('config/universe.json'))['tickers'] if t != 'QQQ']
LOOK, SKIP, TOPN, RSIN, W_MOM = 126, 21, 10, 2, 0.80
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
print('panel bars:', len(prices), 'names:', len(prices.columns))
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()

months = first_trading_day_of_month(prices.index)
wm = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist())
for m in months:
    hist = rets.loc[:m].iloc[-(LOOK + SKIP):-SKIP]
    if len(hist) < 20:
        continue
    mom = hist.mean().dropna()
    if len(mom) < TOPN:
        continue
    picks = list(mom.sort_values(ascending=False).head(TOPN).index)
    wm.loc[m, picks] = 1.0 / len(picks)

delta = prices.diff()
gain = delta.clip(lower=0)
loss = -delta.clip(upper=0)
ag = gain.ewm(alpha=1.0 / RSIN, min_periods=RSIN, adjust=False).mean()
al = loss.ewm(alpha=1.0 / RSIN, min_periods=RSIN, adjust=False).mean()
rsi = 100 - 100 / (1 + ag / al.replace(0, np.nan))
wr = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist())
for i in range(RSIN + 1, len(prices)):
    dt = prices.index[i]
    day = rsi.iloc[i - 1].dropna()
    day = day[np.isfinite(day)]
    if len(day) < TOPN:
        continue
    picks = list(day.sort_values(ascending=True).head(TOPN).index)
    wr.loc[dt, picks] = 1.0 / len(picks)

w = W_MOM * wm + (1 - W_MOM) * wr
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
cost = _tiered_cost_bps(spy, 'barbell_momentum_reversal').reindex(port.index).fillna(5) / 10000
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
    'params': {'w_mom': W_MOM, 'mom': [LOOK, SKIP, TOPN], 'rsi_n': RSIN},
}
print('BARBELL_MOM_RSI2 CYCLE194:')
print(json.dumps(metrics, indent=2))
out = {'family': 'barbell_momentum_reversal', 'id': 'barbell_mom_rsi2', 'cycle': 194,
       'parent': 'wide_mom_top10 (c173) + wide_rsi2_oversold (c183)',
       'pre_registration_ref': 'docs/data/cycle194_prereg_barbell.md',
       'code_sha16': hashlib.sha256(open('tools/run_c194_barbell.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca 106-stock (QQQ excluded), 1910 bars',
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle194_eval_barbell.json', 'w') as f:
    json.dump(out, f, indent=2)
