"""Cycle33: 30-stock MOM 12-1 long-top3/short-bottom3, dollar-neutral-ish (prereg cycle33)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "JPM", "V", "JNJ", "WMT", "MA", "PG", "UNH", "XOM", "HD", "DIS", "BAC", "CVX", "KO", "PEP", "COST", "AVGO", "LLY", "ABBV", "NKE", "CRM", "ORCL", "NFLX", "AMD"]
LOOK, SKIP, TOPN, WUNIT, BORROW = 126, 21, 3, 1.0 / 6, 0.03 / 252
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()

months = first_trading_day_of_month(prices.index)
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
for m in months:
    hist = rets.loc[:m].iloc[-(LOOK + SKIP):-SKIP] if SKIP else rets.loc[:m].iloc[-LOOK:]
    if len(hist) < 20:
        continue
    mom = hist.mean().dropna()
    if len(mom) < 2 * TOPN:
        continue
    longs = list(mom.sort_values(ascending=False).head(TOPN).index)
    shorts = list(mom.sort_values(ascending=True).head(TOPN).index)
    w.loc[m, longs] = WUNIT
    w.loc[m, shorts] = -WUNIT
w = w.shift(1).fillna(0.0)
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)

port = (w * rets).sum(axis=1)
short_notional = w.clip(upper=0).abs().sum(axis=1)
turnover = w.diff().abs().sum(axis=1)
turnover.iloc[0] = w.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'momentum_longshort').reindex(port.index).fillna(5) / 10000
port_net = port - turnover * cost - short_notional * BORROW
spy_r = spy.pct_change().fillna(0).reindex(port.index).fillna(0)
excess = float((1 + port_net).prod() - (1 + spy_r).prod()) * 100
sharpe = safe_sharpe(port_net)
oos = safe_sharpe(port_net.iloc[int(len(port_net) * 0.7):])
tmin = float((w.abs().sum(axis=1) > 1e-9).mean())
dd = max_dd((1 + port_net).cumprod())
trips = int((w.diff().abs().sum(axis=1) > 1e-9).sum())
n = len(port_net)
dsr_30 = recompute_dsr(n, sharpe, 30)

vals = prices.pct_change().reindex(port.index).fillna(0).values
wv = w.values
rng = np.random.default_rng(7)
wins = 0
K = 200
pcost = _tiered_cost_bps(spy, 'momentum_longshort').reindex(port.index).fillna(5).values / 10000
idx = port.index
for _ in range(K):
    shift = int(rng.integers(1, len(port)))
    ps = np.roll(wv, shift, axis=0)
    tn = pd.Series((ps * vals).sum(axis=1), index=idx)
    tsh = pd.Series(np.abs(ps).sum(axis=1) - ps.sum(axis=1), index=idx) / 2  # short notional of null
    tsh = pd.Series(np.clip(-ps, 0, None).sum(axis=1), index=idx)
    tn = tn - pd.Series(np.abs(np.diff(ps, axis=0, prepend=ps[:1])).sum(axis=1), index=idx) * pd.Series(pcost, index=idx) - tsh * BORROW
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
    'params': {'lookback': LOOK, 'skip': SKIP, 'top_n': TOPN, 'w_unit': WUNIT, 'borrow_ann': 0.03},
}
print('MOM_LS_30STK CYCLE33:')
print(json.dumps(metrics, indent=2))
out = {'family': 'momentum_longshort', 'id': 'mom_ls_30stk', 'cycle': 33,
       'pre_registration_ref': 'docs/data/cycle33_prereg_mom_ls.md',
       'code_sha16': hashlib.sha256(open('tools/run_c33_mom_ls.py', 'rb').read()).hexdigest()[:16],
       'paper_only': True, 'cost_model': 'tiered W5 T+1 + 3pct-ann short borrow',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle33_eval_mom_ls.json', 'w') as f:
    json.dump(out, f, indent=2)
