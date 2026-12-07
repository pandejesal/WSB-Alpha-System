"""Cycle206: attention top-10 + 20% VT on extended 2016+ window (prereg cycle206)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

CANDS = [t for t in json.load(open('config/universe.json'))['tickers'] if t != 'QQQ']
PANEL = []
for t in CANDS:
    try:
        d = load_csv(t)
        if str(d.index.min().date()) <= '2016-03-01' and len(d) >= 2400:
            PANEL.append(t)
    except OSError:
        pass
print('extended names:', len(PANEL))
VSHORT, VLONG, TOPN, TGT, RVW, FLOOR, CAP = 20, 63, 10, 0.20, 20, 0.25, 1.0
vol = pd.DataFrame({t: load_csv(t)['volume'] for t in PANEL}).dropna()
cls = pd.DataFrame({t: load_csv(t)['close'] for t in PANEL}).reindex(vol.index)
prices = cls.dropna()
vol = vol.reindex(prices.index)
print('panel bars:', len(prices), 'names:', len(prices.columns), str(prices.index.min().date()))
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()
vratio = vol.rolling(VSHORT).mean() / vol.rolling(VLONG).median().replace(0, np.nan)

months = first_trading_day_of_month(prices.index)
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns.tolist())
for m in months:
    v = vratio.loc[:m].iloc[-1].dropna()
    v = v[np.isfinite(v)]
    if len(v) < TOPN:
        continue
    picks = list(v.sort_values(ascending=False).head(TOPN).index)
    w.loc[m, picks] = 1.0 / len(picks)
w = w.shift(1).fillna(0.0)
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)

port_raw = (w * rets).sum(axis=1)
rv = port_raw.rolling(RVW).std() * np.sqrt(252)
scale = (TGT / rv.replace(0, np.nan)).clip(FLOOR, CAP).fillna(CAP).shift(1).fillna(CAP)
print('scale: mean %.3f min %.3f max %.3f' % (scale.mean(), scale.min(), scale.max()))
wf_ = w.mul(scale, axis=0)
port = (wf_ * rets).sum(axis=1)
turnover = wf_.diff().abs().sum(axis=1)
turnover.iloc[0] = wf_.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'volume_attention').reindex(port.index).fillna(5) / 10000
port_net = port - turnover * cost
spy_r = spy.pct_change().fillna(0).reindex(port.index).fillna(0)
excess = float((1 + port_net).prod() - (1 + spy_r).prod()) * 100
sharpe = safe_sharpe(port_net)
oos = safe_sharpe(port_net.iloc[int(len(port_net) * 0.7):])
tmin = float((wf_.abs().sum(axis=1) > 1e-9).mean())
dd = max_dd((1 + port_net).cumprod())
trips = int((wf_.diff().abs().sum(axis=1) > 1e-9).sum())
n = len(port_net)
dsr_30 = recompute_dsr(n, sharpe, 30)
print('tmin:', round(float(tmin), 4))
assert float(tmin) >= 0.5, 'L056 tmin abort'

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
    praw = pd.Series((ps * vals).sum(axis=1), index=idx)
    rvn = praw.rolling(RVW).std() * np.sqrt(252)
    scn = (TGT / rvn.replace(0, np.nan)).clip(FLOOR, CAP).fillna(CAP).shift(1).fillna(CAP)
    psf = ps * scn.values[:, None]
    tn = pd.Series((psf * vals).sum(axis=1), index=idx)
    tn = tn - pd.Series(np.abs(np.diff(psf, axis=0, prepend=psf[:1])).sum(axis=1), index=idx) * pd.Series(pcost, index=idx)
    if safe_sharpe(tn) >= sharpe:
        wins += 1
perm_p = wins / K
boot_p = stationary_bootstrap_p(np.asarray(port_net.values, dtype=float))
wf = WalkForwardValidator(train_window_days=252, test_window_days=63)
wf_res = wf.validate(pd.DataFrame({'ret': port_net}), lambda d: safe_sharpe(d['ret']) if 'ret' in d else 0.0)

metrics = {
    'sharpe': sharpe, 'cagr': cagr((1 + port_net).cumprod()), 'max_dd': dd,
    'oos': oos, 'trips': trips, 'trades': trips * 2, 'excess': round(excess, 2),
    'tmin': round(float(tmin), 4), 'n_bars': n, 'names': len(prices.columns),
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'vshort': VSHORT, 'vlong': VLONG, 'vol_target': TGT},
}
print('ATTENTION_VT_EXT16 CYCLE206:')
print(json.dumps(metrics, indent=2))
out = {'family': 'volume_attention_voltarget_extended', 'id': 'attention_vt_ext16', 'cycle': 206,
       'parent': 'attention_voltarget (cycle200, sole-fail WF 1.98)',
       'pre_registration_ref': 'docs/data/cycle206_prereg_attention_vt_ext16.md',
       'code_sha16': hashlib.sha256(open('tools/run_c206_attention_vt_ext16.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca extended-window names, 2016-01-04..2026-08-07',
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle206_eval_attention_vt_ext16.json', 'w') as f:
    json.dump(out, f, indent=2)
