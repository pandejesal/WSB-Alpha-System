"""Cycle188: wide distance-pairs top-5, 12m/6m books (prereg cycle188)."""
import pathlib, sys, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from evolve_real import load_csv, max_dd, cagr, _tiered_cost_bps, stationary_bootstrap_p
from src.backtest.metrics import safe_sharpe
from src.backtest.gatespec38_tracks import check_track, recompute_dsr
from src.backtest.walk_forward_engine import WalkForwardValidator

PANEL = [t for t in json.load(open('config/universe.json'))['tickers'] if t != 'QQQ']
FORM, TRADE, TOPP, ENTER, EXIT, GROSS_PP, BORROW = 252, 126, 5, 2.0, 0.5, 0.20, 0.03 / 252
uni = {t: load_csv(t)['close'] for t in PANEL}
prices = pd.DataFrame(uni).dropna()
spy = load_csv('SPY')['close'].reindex(prices.index)
rets = prices.pct_change()
logp = np.log(prices)
cols = prices.columns.tolist()
idx = prices.index

w = pd.DataFrame(0.0, index=idx, columns=cols)
t = FORM
nb = 0
allbooks = []
while t + TRADE <= len(idx):
    f = logp.iloc[t - FORM:t].values  # FORM x N
    norm = f - f[0]
    # pairwise SSD via broadcasting: (N,N) matrix
    diff = norm[:, :, None] - norm[:, None, :]
    ssd = (diff ** 2).sum(axis=0)
    np.fill_diagonal(ssd, np.inf)
    flat = np.argsort(ssd, axis=None)[:TOPP * 3]  # overselect, then greedily de-overlap
    used, books = set(), []
    for fl in flat:
        a, b = fl // len(cols), fl % len(cols)
        if a in used or b in used:
            continue
        xa, xb = f[:, a], f[:, b]
        beta = float(np.polyfit(xb, xa, 1)[0])
        beta = min(3.0, max(0.3, beta))
        spr_f = xa - beta * xb
        mu, sd = float(spr_f.mean()), float(spr_f.std(ddof=1))
        if sd < 1e-9:
            continue
        books.append((cols[a], cols[b], beta, mu, sd))
        used.add(a)
        used.add(b)
        if len(books) == TOPP:
            break
    tseg = idx[t:t + TRADE]
    allbooks.append((tseg, books))
    nb += 1
    t += TRADE
print('books:', nb)

for tseg, books in allbooks:
    state = {k: 0 for k in range(len(books))}
    for dt in tseg:
        la = logp.loc[dt]
        for k, (a, b, beta, mu, sd) in enumerate(books):
            z = ((la[a] - beta * la[b]) - mu) / sd
            s = state[k]
            if s == 0 and abs(z) > ENTER:
                s = -1 if z > 0 else 1
            elif s != 0 and abs(z) < EXIT:
                s = 0
            state[k] = s
            if s != 0:
                wa = s * GROSS_PP / (1 + beta) / TOPP
                wb = -s * beta * GROSS_PP / (1 + beta) / TOPP
                w.loc[dt, a] += wa
                w.loc[dt, b] += wb
print('active_days:', int((w.abs().sum(axis=1) > 1e-9).sum()))
w = w.shift(1).fillna(0.0)  # T+1
w = w.ffill().fillna(0.0)
tmin_chk = float((w.abs().sum(axis=1) > 1e-9).mean())
print('tmin:', round(tmin_chk, 4))
assert tmin_chk >= 0.05, 'pairs tmin abort'

port = (w * rets).sum(axis=1)
short_not = w.clip(upper=0).abs().sum(axis=1)
turnover = w.diff().abs().sum(axis=1)
turnover.iloc[0] = w.iloc[0].abs().sum()
cost = _tiered_cost_bps(spy, 'statarb_pairs').reindex(port.index).fillna(5) / 10000
port_net = port - turnover * cost - short_not * BORROW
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
for _ in range(K):
    shift = int(rng.integers(1, len(port)))
    ps = np.roll(wv, shift, axis=0)
    tn = pd.Series((ps * vals).sum(axis=1), index=port.index)
    tsh = pd.Series(np.clip(-ps, 0, None).sum(axis=1), index=port.index)
    tn = tn - pd.Series(np.abs(np.diff(ps, axis=0, prepend=ps[:1])).sum(axis=1), index=port.index) * pd.Series(pcost, index=port.index) - tsh * BORROW
    if safe_sharpe(tn) >= sharpe:
        wins += 1
perm_p = wins / K
boot_p = stationary_bootstrap_p(np.asarray(port_net.values, dtype=float))
wf = WalkForwardValidator(train_window_days=252, test_window_days=63)
wf_res = wf.validate(pd.DataFrame({'ret': port_net}), lambda d: safe_sharpe(d['ret']) if 'ret' in d else 0.0)

metrics = {
    'sharpe': sharpe, 'cagr': cagr((1 + port_net).cumprod()), 'max_dd': dd,
    'oos': oos, 'trips': trips, 'trades': trips * 2, 'excess': round(excess, 2),
    'tmin': round(tmin, 4), 'n_bars': n, 'books': nb,
    'dsr': round(dsr_30, 4), 'dsr_100': round(recompute_dsr(n, sharpe, 100), 4),
    'perm_p': round(perm_p, 4), 'boot_p': round(boot_p, 4),
    'wf_status': wf_res.get('status'), 'wf_reason': wf_res.get('reason', ''),
    'check_tracks': check_track({'sharpe': sharpe, 'max_dd': dd, 'oos': oos, 'excess': excess,
                                 'dsr': dsr_30, 'tmin': tmin, 'trips': trips,
                                 'perm_p': perm_p, 'boot_p': boot_p}),
    'params': {'formation': FORM, 'trading': TRADE, 'top_pairs': TOPP, 'enter_z': ENTER, 'exit_z': EXIT},
}
print('WIDE_PAIRS_TOP5 CYCLE188:')
print(json.dumps(metrics, indent=2))
out = {'family': 'statarb_pairs_wide', 'id': 'wide_pairs_top5', 'cycle': 188,
       'parent': 'dist_pairs_top5 (cycle36, narrow panel, flat)',
       'pre_registration_ref': 'docs/data/cycle188_prereg_wide_pairs.md',
       'code_sha16': hashlib.sha256(open('tools/run_c188_wide_pairs.py', 'rb').read()).hexdigest()[:16],
       'panel': 'alpaca 106-stock (QQQ excluded), 1910 bars',
       'paper_only': True, 'cost_model': 'tiered W5 T+1 + 3pct-ann short borrow',
       'metrics': metrics, 'wf': wf_res, 'spy_baseline_same_window': True}
pathlib.Path('docs/data').mkdir(parents=True, exist_ok=True)
with open('docs/data/cycle188_eval_wide_pairs.json', 'w') as f:
    json.dump(out, f, indent=2)
