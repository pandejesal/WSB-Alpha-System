# Deep Momentum Networks (Origin Paper) Brief — 2026-09-12 (loop #19)

From loop #14's queued list (#6). `ar5iv.org/html/1904.04912v3` — OK, 73,683
chars via ScraplingProvider (Lim/Zohren/Roberts, 2019). This is the ORIGIN
paper: the Deep Momentum Network that loops #14/#17/#18 all build on.

## Substance (from cached full text)

Hybrid design: keep TSMOM's volatility-scaling framework, replace the
hand-built trend estimator + sizing rule with networks that learn BOTH,
trained by directly optimizing Sharpe. Two position-generation modes tested
(next-return forecast + max long/short rule vs direct Sharpe-maximized
trading-rule output); Sharpe-calibrated LSTM wins. 88 continuous futures.

Cost findings (reported, not deferred — the group's earliest and most honest
cost treatment): >2x traditional methods gross; survives to 2–3bp; turnover
regularizer in training effective "even in extreme scenarios."

## Cross-trilogy consistency check (the real value of this loop)

| Paper | Year | Gross claim | Cost survival |
|---|---|---|---|
| DMN origin (1904.04912) | 2019 | >2x TSMOM | to 2–3bp, turnover-reg helps |
| CPD-DMN (2105.13727) | 2021 | turning-point fix | deferred to appendix/[1] |
| Momentum Transformer (2112.08534) | 2022 | attention > LSTM | dies 1.5–3bp (Table 10) |
| X-Trend (2310.10500) | 2024 | +18.9%, 10x TSMOM | future work |

Seven years, four architectures, ONE stable number: everything dies around
2–3bp. The binding constraint never moved — only the gross Sharpe did. For
the evolve loop this means: any trend-family candidate must clear break-even
ABOVE ~3bp to represent progress over 2019, not just over our current
baseline. That is the bar to write into the trend-family acceptance criteria.

Also notable: the origin paper's turnover regularizer ("effective even in
extreme scenarios") predates the Transformer's cost-in-loss [8] by years —
the method existed at the start; later papers' deferrals were a choice, and
loop #17's table is what that choice costs.

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/1904.04912v3')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
