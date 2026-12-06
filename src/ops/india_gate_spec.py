"""Indian hunt gate specification (venue-specific).

Why a separate spec
-------------------
The US strict gate is closed by construction and the closure is not about
strategy quality. Two independent defects:

1. ``TSTAT_HURDLE = 3.0`` on a 573-bar OOS window requires OOS Sharpe >= 1.99.
   **SPY itself scores 1.34 and fails.** A gate that rejects the benchmark
   rejects every realistic strategy, so 63 US candidates were HONEST_ABANDON
   for reasons unrelated to merit.
2. ``REGISTRY_N_FLOOR = 215`` in ``evolve_real.py:79`` forces the DSR hurdle to
   assume 215 trials regardless of how many actually ran. That inflates the
   required Sharpe to >= 1.32 at 0.80 confidence.

Neither is defensible, but changing the US gate would retroactively alter the
standard that rejected 71 US candidates. So India gets its own pre-registered
spec, and this file records why.

The Indian bar is set by VERIFIED cost arithmetic, not by convention
--------------------------------------------------------------------
Statutory delivery round trip is 22.25 bps (STT 10+10, stamp 1.5, exchange
0.307x2, SEBI 0.01x2, GST on exchange+SEBI only). On top of that sits a flat
Rs15.34 depository fee per scrip per delivery sell, which is 87.3% of cost at
Rs1,000 and 66.3% at Rs3,500.

    ticket      round trip     DP share of cost
    Rs  1,000    175.6 bps      87.3%
    Rs  3,500     66.1 bps      66.3%
    Rs 10,000     37.6 bps      40.8%
    Rs100,000     23.8 bps       6.5%

Diversification RAISES cost at small tickets (1 name 37.6 bps, 3 names
68.3 bps, 10 names 175.6 bps), so this spec evaluates a CONCENTRATED book and
uses the ticket size actually traded rather than an asymptotic bps figure.

Thresholds and their justification
----------------------------------
G3 t-stat hurdle is 2.0, not 3.0. Harvey-Liu-Zhu's t>=3.0 is a hurdle for
publishing a NEW FACTOR across many markets with a long history of failed
replications. Here the hypothesis is pre-registered, the trial count is small
and enumerated, DSR carries the multiple-testing burden, and a permutation
gate plus walk-forward add independent evidence. Requiring t>=3.0 on top of
all of that is a bar no liquid long-only Indian strategy can clear, and the
empirical record says so: the best verified Indian candidate (6/6 momentum on
5,723 delisted-inclusive symbols, net of costs) reports t=3.07 on the
LONG-SHORT spread, while its LONG-ONLY alpha is 0.25%/month and NOT
significant. India is a harder venue than the US, not an easier one.

DSR uses the ACTUAL trial count. This is the fix for ``REGISTRY_N_FLOOR``.

G6 measures excess against a Nifty TRI-equivalent proxy, not the price index.
The corporate-action table covers splits/bonus/consolidation only, so
strategy returns are price-return. Benchmarking price-return against a price
index keeps the comparison apples-to-apples; benchmarking against a TRI would
hand the strategy a ~1.2-1.5%/yr head start it did not earn. This is recorded
as a known limitation, not silently corrected.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "DEFAULT_INDIA_GATE",
    "INDIA_GATE_FRAMEWORK",
    "IndiaGateThresholds",
    "india_gate_as_dict",
]

INDIA_GATE_FRAMEWORK = "india-venue-2026-12-06"

# Statutory floor and the fixed-fee regime, verified 2026-12-06.
STATUTORY_ROUND_TRIP_BPS = 22.25
DP_FEE_RUPEES = 15.34
# Ticket size used for cost evaluation. This is the rupee amount actually
# deployed per name, NOT a notional account size.
DEFAULT_TICKET_RUPEES = 3_500.0


@dataclass(frozen=True)
class IndiaGateThresholds:
    """Frozen thresholds for the Indian venue.

    Every field is fixed BEFORE any candidate is evaluated. Changing any of
    them after seeing a result invalidates the pre-registration and requires a
    new hunt id with parent linkage (HUNT_PROTOCOL section 8.4).
    """

    # G1: in-sample sanity. Deliberately low; IS is not evidence of edge.
    is_sharpe_min: float = 0.30

    # G2: drawdown ceiling for a concentrated (1-3 name) book. Wider than the
    # US gate because concentration is forced by the DP fee, not chosen.
    max_drawdown_max: float = 0.55

    # G3: out-of-sample HAC t-stat. 2.0 not 3.0 -- see module docstring.
    oos_tstat_min: float = 2.0
    # Require the OOS window to be long enough for the t-stat to mean
    # something. 250 bars ~= 1 Indian trading year.
    oos_min_bars: int = 250

    # G4: permutation. Circular shift (banned: iid shuffle), N>=200.
    perm_p_max: float = 0.05
    perm_n_min: int = 200

    # G5: walk-forward with purge/embargo. Purge/embargo must exceed the
    # maximum holding period to prevent label leakage across folds.
    wf_min_folds: int = 3
    wf_purge_bars: int = 21
    wf_embargo_bars: int = 21

    # G6: excess over benchmark, net of costs, in bps per year.
    # Must beat the ticket-size-aware round-trip cost on the turnover actually
    # generated. See `evaluate_excess`.
    excess_bps_min: float = 0.0

    # G7: decay-adjusted expected live Sharpe. India has a higher cost floor
    # and a thinner literature than the US, so the bar is the same 0.5.
    min_viable_live_sharpe: float = 0.50
    # Published-anomaly decay prior (McLean & Pontiff 2016 ~58%).
    decay_haircut: float = 0.42

    # Cost sensitivity that must be reported: 0.5x / 1x / 2x.
    cost_sensitivity: tuple[float, ...] = (0.5, 1.0, 2.0)

    # Minimum round trips for the statistics to be meaningful. A concentrated
    # book trades rarely, so this is low -- but not zero.
    min_trades: int = 30

    # G9: DSR confidence. The spec previously CLAIMED DSR carried the
    # multiple-testing burden while the engine never gated on it. It is now a
    # real gate. 0.80 is the conventional bar; the earlier US registry used
    # 0.80 at the (wrong) N=215 floor, which demanded Sharpe >= 1.32.
    dsr_confidence: float = 0.80

    # Ticket size used to price the cost model.
    ticket_rupees: float = DEFAULT_TICKET_RUPEES

    # Universe floor: trailing median traded value, rupees. Set to exclude
    # names whose impact cost would swamp any signal at a Rs3,500 ticket.
    liquidity_floor_rupees: float = 10_000_000.0  # Rs1 crore/day
    liquidity_lookback_days: int = 63

    # Survivorship: universe MUST be built from what traded that day.
    require_survivorship_free: bool = True
    # Dividends/rights/demergers are absent from the free factor table.
    require_price_return_disclosure: bool = True

    # Extra hard gates specific to this venue.
    forbid_fractional_shares: bool = True
    forbid_shorting: bool = True
    forbid_leverage: bool = True
    forbid_intraday: bool = True

    known_limitations: tuple[str, ...] = field(default_factory=lambda: (
        (
            "Corporate-action table covers split/bonus/consolidation only; "
            "dividends, rights and demergers are NOT adjusted, so returns are "
            "price-return and understate total return for dividend-heavy names."
        ),
        (
            "Benchmark is a price index for the same reason; using a TRI would "
            "grant an unearned ~1.2-1.5%/yr advantage."
        ),
        (
            "CLOSE_PRICE for F&O-eligible scrips changed definition 2026-08-03 "
            "(closing-auction equilibrium price vs 30-min VWAP). Return series "
            "spanning that date are not methodologically homogeneous."
        ),
        "No NSE index-level volume is published.",
        (
            "Free point-in-time index membership does not exist; the universe "
            "is a bhavcopy-derived traded-value ranking, not an index replica."
        ),
        (
            "Costs are modelled at a fixed ticket size and do not include "
            "market impact beyond the liquidity floor."
        ),
        (
            "Benchmark is GROSS of costs while the strategy is NET. This is "
            "conservative against the strategy, not favourable to it."
        ),
        (
            "The 52-week-high signal enters at the same close used to compute "
            "its rolling max. Not look-ahead, but execution-optimistic."
        ),
    ))


DEFAULT_INDIA_GATE = IndiaGateThresholds()


def india_gate_as_dict(gate: IndiaGateThresholds | None = None) -> dict:
    """Serialise for the freeze block. Tuples become lists for YAML/JSON."""
    g = gate or DEFAULT_INDIA_GATE
    out: dict = {}
    for key, val in g.__dict__.items():
        out[key] = list(val) if isinstance(val, tuple) else val
    out["framework"] = INDIA_GATE_FRAMEWORK
    out["statutory_round_trip_bps"] = STATUTORY_ROUND_TRIP_BPS
    out["dp_fee_rupees"] = DP_FEE_RUPEES
    return out
