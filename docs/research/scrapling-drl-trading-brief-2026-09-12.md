# Deep RL for Trading Brief: Behavior Over Numbers — 2026-09-12 (loop #20)

Last queued paper from loop #14's list (#5). `ar5iv.org/html/1911.10107v1` —
OK, 49,539 chars via ScraplingProvider (Zhang/Zohren/Roberts, Oxford-Man,
2019). DQN, policy gradients, A2C on 50 liquid futures 2011–2019, TSMOM
features + technicals as state, vol-scaled rewards, discrete and continuous
actions.

## What this paper adds (behavior, not Sharpe)

- Learned policies hold through large trends WITHOUT changing positions and
  scale down/hold through consolidation — the turnover virtue emerging from
  training rather than imposed by regularizer. King's-path behavior: the
  network discovers low turnover on its own when costs are in the environment.
- Asset-class split: trend works in fixed income (trending), suffers in FX
  (mean-reverting). Regime-dependence stated plainly — a 2019 precedent for
  loop #7/#9's regime-conditioning notes.
- RL reward hypothesis ≡ modern portfolio theory under linear utility
  (theoretical bridge); concave (Sharpe-like) utilities flagged as the
  follow-up, pointing to distributional RL.

## Costing caveat (verified)

"Positive profits despite heavy transaction costs" is ASSERTED, never
quantified — no bps table, no break-even number. Against loop #17's Table 10
this is the weaker evidence standard: an adjective where a number belongs.
Rule for citing this paper internally: quote the BEHAVIORAL findings (hold
trends, scale down in chop), never the cost claim. Any evolve-loop RL trial
inherits loop #17's break-even-bps requirement in full.

## Series ledger (20 loops)

Tool capability (#1–#3) · momentum/low-vol shorts (#4–#10) · PEAD (#11) ·
VRP/quality (#12) · WSB sentiment (#13) · CTA/trend trilogy + origin + DRL
(#14, #17–#20) · honest evaluation + Minerva (#15–#16). The loop #14 reading
list is now fully ingested except the China-market paper (1702.07374, lowest
priority — single-market study). Remaining universe gaps per #16: SMC,
dual_momentum specifics, ManAHL internals (no arXiv venue — industry/SSRN
lane if ever pursued).

## Repro

    cd WSB-Alpha-System-build
    PYTHONPATH=. python -c "
    from src.research.scrapling_provider import ScraplingProvider
    print(len(ScraplingProvider().fetch_content('https://ar5iv.org/html/1911.10107v1')))"

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
