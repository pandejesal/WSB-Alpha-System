"""Cycle32: WSB-sentiment top-3 + past-only vol-target overlay (prereg cycle32)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, first_trading_day_of_month, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "NFLX", "AMD"]
TGT, RVWIN, FLOOR, CAP = 0.20, 20, 0.25, 1.0
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()

sent = pd.read_csv('wsb_factual_research_data.csv', encoding='utf-8-sig')
sent['post_date'] = pd.to_datetime(sent['post_date'])
sent = sent[sent['ticker'].isin(PANEL)]

months = first_trading_day_of_month(prices.index)
w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
for m in months:
    m_ts = pd.Timestamp(m) if not isinstance(m, pd.Timestamp) else m
    win_rows = sent[(sent['post_date'] > m_ts - pd.Timedelta(days=63)) & (sent['post_date'] <= m_ts)]
    if win_rows.empty:
        continue
    score = win_rows.groupby('ticker')['normalized_sentiment_score'].mean()
    score = score.reindex(prices.columns).dropna()
    if len(score) == 0:
        continue
    picks = list(score.sort_values(ascending=False).head(3).index)
    w.loc[m, picks] = 1.0 / len(picks)
w = w.shift(1).fillna(0.0)
mask_zero = w.abs().sum(axis=1) < 1e-9
w[mask_zero] = np.nan
w = w.ffill().fillna(0.0)

port_raw = (w * rets).sum(axis=1)
rv = port_raw.rolling(RVWIN).std() * np.sqrt(252)
scale = (TGT / rv.replace(0, np.nan)).clip(FLOOR, CAP).fillna(CAP).shift(1).fillna(CAP)
wf_ = w.mul(scale, axis=0)
port = (wf_ * rets).sum(axis=1)

turnover = wf_.diff().abs().sum(axis=1)
turnover.iloc[0] = wf_.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'wsb_sentiment').reindex(port.index).fillna(5) / 10000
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

vals = prices.pct_change().reindex(port.index).fillna(0).values
wv = w.values
rng = np.random.default_rng(7)
wins = 0
K = 200
pcost = _tiered_cost_bps(spy, 'wsb_sentiment').reindex(port.index).fillna(5).values / 10000
idx = port.index
for _ in range(K):
    shift = int(rng.integers(1, len(port)))
    ps = np.roll(wv, shift, axis=0)
    praw = pd.Series((ps * vals).sum(axis=1), index=idx)
    rvn = praw.rolling(RVWIN).std() * np.sqrt(252)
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
    'tmin': round(tmin, 4), 'n_bars': n,
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'vol_target': TGT, 'rv_window': RVWIN, 'scale_floor': FLOOR, 'scale_cap': CAP},
}
print('WSB_SENTIMENT_TOP3_VT CYCLE32:')
print(json.dumps(metrics, indent=2))
out = {'family': 'wsb_sentiment', 'id': 'wsb_sentiment_top3_vt', 'cycle': 32,
       'parent': 'wsb_sentiment_top3 (cycle31 HONEST_ABANDON)',
       'pre_registration_ref': 'docs/data/cycle32_prereg_wsb_sentiment_vt.md',
       'code_sha16': hashlib.sha256(open('tools/run_c32_sentiment_vt.py', 'rb').read()).hexdigest()[:16],
       'paper_only': True, 'cost_model': 'tiered W5 T+1',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle32_eval_wsb_sentiment_vt.json', 'w') as f:
    json.dump(out, f, indent=2)
