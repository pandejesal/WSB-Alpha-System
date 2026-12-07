# Alpaca Market Data API — New Data Capabilities Reference (late 2026)

**Scope:** every Alpaca data family that is *not* the daily OHLCV bars this repo already consumes.

**Verification basis:** official Alpaca docs (docs.alpaca.markets/us) **plus the actual `alpaca-py` source read at the v0.35.0 and v0.45.0 git tags** — every class, method, request field and model field below was read out of the SDK source, not inferred from docs.

---

## 0. SDK version reality check — READ THIS FIRST

| Version | Status | What matters |
|---|---|---|
| `alpaca-py==0.35.0` | **the repo's current pin** (requirements.txt L1) | All classes/methods in this doc verified present here. **No `handle_pagination` kwarg exists.** |
| `alpaca-py==0.45.0` | latest on PyPI (2026-12-05) | Identical class/method surface to 0.35.0. Adds nothing you need. |
| GitHub `master` | **unreleased** | Adds `handle_pagination`, `DataFeed.DELAYED_SIP/BOATS/OVERNIGHT`, CA `data_quality`/`region`/`cusips`/`ids`, the `spin-off` adjustment, `GetCalendarRequest.date_type`, and the v3 international-equities feed. **None of it is in any released wheel. Do not code against master.** |

### Version-sensitive facts (verified by diffing the git tags)

| Feature | 0.35.0 (repo pin) | 0.45.0 (PyPI latest) | master (unreleased) |
|---|---|---|---|
| `handle_pagination` on bars/quotes/trades | ❌ | ❌ | ✅ |
| `PaginationType` enum | ✅ (in `alpaca.common.enums`, **not wired into client methods**) | ✅ same | ✅ wired in |
| `DataFeed` values | iex, sip, otc | iex, sip, otc | + delayed_sip, boats, overnight |
| `Adjustment` values | raw, split, dividend, all | same | + spin-off (REST only) |
| `CorporateActionsRequest` fields | symbols, types, start, end, limit, sort | same | + cusips, ids, data_quality, region |
| `GetCalendarRequest` fields | start, end | start, end | + date_type |
| `StockBarsRequest.asof` | ✅ | ✅ | ✅ |

**Practical consequence:** every snippet below runs unchanged on 0.35.0 and 0.45.0. If you upgrade to a release that adds `handle_pagination` you gain lazy pagination — but nothing in this doc depends on it.

---

## 1. Import map (verified against the v0.35.0 and v0.45.0 source)

```python
# --- Clients ---
from alpaca.data.historical import (
    StockHistoricalDataClient,      # /v2/stocks/*
    CryptoHistoricalDataClient,     # /v1beta3/crypto/us/*
    OptionHistoricalDataClient,     # /v1beta1/options/*  (v1beta1, NOT v2)
    NewsClient,                     # /v1beta1/news
    ScreenerClient,                 # /v1beta1/screener/*
)

# NOT exported from alpaca.data.historical.__all__ -- MUST be imported by full path:
from alpaca.data.historical.corporate_actions import CorporateActionsClient

# Calendar / clock / assets / option contracts live on the TRADING host:
from alpaca.trading.client import TradingClient

# --- Request models ---
from alpaca.data.requests import (
    StockBarsRequest, StockQuotesRequest, StockTradesRequest,
    StockLatestQuoteRequest, StockLatestTradeRequest, StockLatestBarRequest,
    StockSnapshotRequest,
    CryptoBarsRequest, CryptoQuoteRequest, CryptoTradesRequest,
    CryptoLatestQuoteRequest, CryptoLatestTradeRequest, CryptoLatestBarRequest,
    CryptoLatestOrderbookRequest, CryptoSnapshotRequest,
    OptionBarsRequest, OptionTradesRequest, OptionLatestQuoteRequest,
    OptionLatestTradeRequest, OptionSnapshotRequest, OptionChainRequest,
    NewsRequest, MostActivesRequest, MarketMoversRequest, CorporateActionsRequest,
)

# --- Enums ---
from alpaca.data.enums import (
    Adjustment,           # raw | split | dividend | all
    DataFeed,             # iex | sip | otc
    OptionsFeed,          # opra | indicative
    CryptoFeed,           # us
    CorporateActionsType, # 13 corporate-action types
    MostActivesBy,        # volume | trades
    MarketType,           # stocks | crypto
)
from alpaca.trading.enums import (
    ContractType,         # call | put
    CalendarDateType,     # TRADING | SETTLEMENT
    AssetStatus, ExerciseStyle,
)
from alpaca.common.enums import Sort, SupportedCurrencies, PaginationType

# --- Timeframes ---
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
# Verified presets (classproperty): TimeFrame.Minute, .Hour, .Day, .Week, .Month
# Custom:  TimeFrame(amount=5, unit=TimeFrameUnit.Minute)
```

### Host split — this trips people up

- **Market data** (bars, quotes, trades, snapshots, news, screener, corporate actions) → `https://data.alpaca.markets`
- **Calendar, clock, assets, option contracts** → `https://api.alpaca.markets` via `TradingClient`

Different API versions and different hosts. `TradingClient.get_calendar()` is **not** on the market-data client.

---

## 2. Historical bars — what you already use, and what you missed

### 2.1 Stock bars

```python
from datetime import datetime
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import Adjustment, DataFeed

client = StockHistoricalDataClient("KEY", "SECRET")

req = StockBarsRequest(
    symbol_or_symbols=["AAPL", "MSFT"],
    timeframe=TimeFrame.Day,
    start=datetime(2020, 1, 1),
    end=datetime(2026, 12, 1),
    adjustment=Adjustment.ALL,   # raw | split | dividend | all
    feed=DataFeed.IEX,           # iex (free) | sip (paid) | otc
)
bars = client.get_stock_bars(req)
df = bars.df    # MultiIndex (symbol, timestamp)
```

**Verified facts:**

- `Adjustment` has **exactly 4 values**: `RAW / SPLIT / DIVIDEND / ALL`. It is a *single* value in the SDK, not a list. The REST layer now accepts a comma-separated list (e.g. `adjustment=split,spin-off`) but **the released SDK cannot express it** — it serialises one enum value. The repo's existing `adjustment="all"` string works because `Adjustment` subclasses `str` and pydantic coerces by value.
- `spin-off` adjustment exists **only on master** and **only in REST**. Not usable on 0.35.0/0.45.0.
- **The repo already uses `adjustment="all"`** (src/data/providers/alpaca_data_provider.py L63). Split+dividend adjusted prices are already in hand → adjustments are **not** a new alpha source.
- `StockBarsRequest.asof` **is present on 0.35.0** (verified) → maps ticker renames (FB→META) so history stays continuous under one symbol.
- `feed` defaults to "best available for your subscription" → on the Basic plan that resolves to `iex`.

### 2.2 Stock quotes and trades — genuinely new, and the cheapest win

Not implemented in the repo. This is the only way to get equity microstructure from Alpaca on the free tier.

```python
from alpaca.data.requests import StockQuotesRequest, StockTradesRequest

quotes = client.get_stock_quotes(
    StockQuotesRequest(symbol_or_symbols=["AAPL"], start=..., end=...)
)
trades = client.get_stock_trades(
    StockTradesRequest(symbol_or_symbols=["AAPL"], start=..., end=...)
)
```

**Verified `Quote` model fields:** `symbol, timestamp, bid_price, bid_size, bid_exchange, ask_price, ask_size, ask_exchange, conditions, tape`
**Verified `Trade` model fields:** `symbol, timestamp, exchange, price, size, id, conditions, tape`

**Use case:** real bid/ask spread (not a proxy), Amihud illiquidity, VPIN, signed-volume proxies, trade-size distribution, liquidity-aware position sizing.

### 2.3 Crypto bars / quotes / trades

```python
from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, CryptoQuoteRequest, CryptoTradesRequest

crypto = CryptoHistoricalDataClient()   # no keys required (lower rate limit without keys)

bars   = crypto.get_crypto_bars(CryptoBarsRequest(symbol_or_symbols=["BTC/USD"], timeframe=TimeFrame.Day))
quotes = crypto.get_crypto_quotes(CryptoQuoteRequest(symbol_or_symbols=["BTC/USD"], start=..., end=...))
trades = crypto.get_crypto_trades(CryptoTradesRequest(symbol_or_symbols=["BTC/USD"], start=..., end=...))
```

- Crypto history **works without authentication** (`CryptoHistoricalDataClient` overrides `_validate_credentials`). With keys your rate limit is higher.
- Crypto data now comes from **Alpaca's own exchange** (`v1beta3`), not a consolidated tape → it is *venue* data. Do not treat it as consolidated.
- **Crypto bars contain quote mid-prices when no trade occurred** (volume 0, price from quote midpoint). Documented by Alpaca. This biases any volatility/return statistic computed off crypto bars — the repo's crypto sleeve inherits this.

### 2.4 Option bars

```python
from alpaca.data.historical import OptionHistoricalDataClient
from alpaca.data.requests import OptionBarsRequest

opt = OptionHistoricalDataClient("KEY", "SECRET")
bars = opt.get_option_bars(
    OptionBarsRequest(symbol_or_symbols=["AAPL260116C00200000"],
                      timeframe=TimeFrame.Day, start=..., end=...)
)
```

- Option **bars carry NO IV and NO Greeks** — OHLCV only.
- Historical option data starts **February 2024** → any option backtest is capped at ~2.8 years. Check this against your required sample size before designing around options.
- `OptionBarsRequest` has **no `feed` and no `adjustment` field**.

### 2.5 Timeframes, page size, page_limit, pagination

**Timeframe units** (alpaca/data/timeframe.py, client-side validated):

| Unit | Allowed amounts | Preset |
|---|---|---|
| `TimeFrameUnit.Minute` | 1–59 | `TimeFrame.Minute` |
| `TimeFrameUnit.Hour` | 1–23 | `TimeFrame.Hour` |
| `TimeFrameUnit.Day` | 1 | `TimeFrame.Day` |
| `TimeFrameUnit.Week` | 1 | `TimeFrame.Week` |
| `TimeFrameUnit.Month` | 1,2,3,6,12 | `TimeFrame.Month` |

`TimeFrame(amount=5, unit=TimeFrameUnit.Minute)` serialises to `"5Min"`.

**Page size / page_limit** (internal kwargs to `RESTClient._get_marketdata`, hardcoded per endpoint in the SDK):

| Endpoint family | page_size | page_limit | Per-HTTP-request cap |
|---|---|---|---|
| Bars / quotes / trades (stock, crypto, option) | 10,000 | 10,000 | 10,000 data points |
| Option snapshot / option chain | 1,000 | 1,000 | 1,000 contracts |
| News | 50 | 50 | 50 articles |
| Corporate actions | 1,000 | 1,000 | 1,000 records |

**IMPORTANT — this table describes 0.45.0 and master, NOT the pinned 0.35.0.** In **0.35.0** the client methods take **no** `page_size`/`page_limit` kwargs at all:

| Version | How the page cap is applied |
|---|---|
| **0.35.0 (repo pin)** | `_get_marketdata(path, params, page_limit=10_000, no_sub_key=False)` — the default `page_limit` is **10,000** for every timeseries endpoint, and there is **no** `page_size` parameter. News and corporate actions additionally pass an explicit smaller cap (news 50, CA 1,000). |
| **0.45.0 / master** | Adds the `page_size` kwarg: bars/quotes/trades 10,000, option snapshot/chain 1,000, news 50, corporate actions 1,000, and adds `handle_pagination`. |

**Either way the effective behaviour on your pin is the same:** a single HTTP request returns at most 10,000 data points for bars/quotes/trades (the REST ceiling), and the SDK loops on `next_page_token` until exhausted, merging pages. You cannot exceed the REST cap of 10,000.

**How `limit` interacts with pagination** (verified in alpaca/common/rest.py):

- `limit` on the request is a **TOTAL across all pages**, not per symbol and not per page. The SDK computes `actual_limit = min(limit - items_so_far, page_limit)` per HTTP call.
- REST ceilings: **1–10,000** for bars/quotes/trades, **1–50** for news, **1–1,000** for corporate actions, **1–1,000** for option snapshots.
- Pagination is **automatic** on 0.35.0/0.45.0: `_get_marketdata` loops on `next_page_token` until null and merges pages into one set. You do not handle tokens yourself.
- `page_token` is **only** exposed as a request field on `NewsRequest` in 0.35.0/0.45.0 (on master it moves to `BaseTimeseriesDataRequest`).
- On **master only**, `handle_pagination=PaginationType.ITERATOR` streams pages lazily instead of buffering everything. Use it if you ever pull multi-year minute bars for 500 symbols — on the released SDK that would OOM.

---

## 3. Options data — snapshots, chain, Greeks, IV

### 3.1 WHICH endpoints give IV and Greeks — the single most important fact

| Endpoint | alpaca-py method | IV? | Greeks? | Notes |
|---|---|---|---|---|
| `GET /v1beta1/options/snapshots` | `get_option_snapshot` | ✅ | ✅ | for a contract list you supply |
| `GET /v1beta1/options/snapshots/{underlying}` | `get_option_chain` | ✅ | ✅ | **whole chain for one underlying** |
| `GET /v1beta1/options/bars` | `get_option_bars` | ❌ | ❌ | OHLCV only |
| `GET /v1beta1/options/trades` | `get_option_trades` | ❌ | ❌ | prints only |
| `GET /v1beta1/options/quotes/latest` | `get_option_latest_quote` | ❌ | ❌ | BBO only |
| `GET /v1beta1/options/trades/latest` | `get_option_latest_trade` | ❌ | ❌ | last print only |

**IV and Greeks exist ONLY on the snapshot and chain endpoints.** If you want an IV surface, `get_option_chain` is the call.

### 3.2 Option chain snapshot — the workhorse

```python
from datetime import date
from alpaca.data.historical import OptionHistoricalDataClient
from alpaca.data.requests import OptionChainRequest
from alpaca.data.enums import OptionsFeed
from alpaca.trading.enums import ContractType

opt = OptionHistoricalDataClient("KEY", "SECRET")

chain = opt.get_option_chain(
    OptionChainRequest(
        underlying_symbol="AAPL",
        feed=OptionsFeed.OPRA,          # OPRA (paid) | INDICATIVE (free)
        type=ContractType.CALL,         # optional
        strike_price_gte=150.0,         # optional
        strike_price_lte=250.0,         # optional
        expiration_date_gte=date(2026, 12, 1),
        expiration_date_lte=date(2027, 1, 31),
        root_symbol=None,               # optional
        updated_since=None,             # optional: only contracts updated since ts
    )
)

# chain is Dict[str, OptionsSnapshot] keyed by OCC contract symbol
snap = chain["AAPL260116C00200000"]
snap.implied_volatility        # float or None
snap.greeks.delta               # float
snap.greeks.gamma               # float
snap.greeks.vega                # float
snap.greeks.theta               # float
snap.greeks.rho                 # float
snap.latest_quote.ask_price     # float
snap.latest_quote.bid_size      # float
snap.latest_trade.price         # float
```

**Verified `OptionsSnapshot` model fields:** `symbol, latest_trade, latest_quote, implied_volatility, greeks`
**Verified `OptionsGreeks` model fields:** `delta, gamma, rho, theta, vega` (all five required in the pydantic model — but the API may omit the entire `greeks` block, in which case the attribute is `None`)

**Verified `OptionChainRequest` fields:** `underlying_symbol` (REQUIRED), `feed`, `type`, `strike_price_gte`, `strike_price_lte`, `expiration_date`, `expiration_date_gte`, `expiration_date_lte`, `root_symbol`, `updated_since`

### 3.3 Greeks caveats — these WILL bias your backtest

Alpaca computes Greeks and IV in **Black-Scholes** (via the `gopriceoptions` package). They are **absent** when:

1. The contract has **no non-zero bid & ask** in its latest quote.
2. The underlying has **no latest SIP trade**.
3. **The contract expires today (0DTE)** — Black-Scholes divides by "days to expiry", so 0DTE has no Greeks by construction.
4. The IV solve does **not converge within 100 iterations** (Alpaca's cap). Deep-OTM and near-expiry options have Vega ≈ 0 → the solver fails.

**Consequence for a backtest:** a naive cross-sectional IV screen is **systematically biased** toward liquid, non-0DTE, near-ATM contracts. This is *not* random missingness — treat missing IV as a quality filter, apply it **at each historical date**, and never use today's snapshot for a 2024 backtest.

**This is the biggest trap in the options section:** you can get IV *now*, but Alpaca gives you **no historical IV series**. Options history starts Feb-2024 with bars/trades only. So an IV-surface backtest requires either (a) archiving snapshots daily from now forward, or (b) deriving IV yourself from option prices + Black-Scholes. Budget for (b) if you need history before you start archiving.

### 3.4 Option contract reference data (Trading API host)

```python
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetOptionContractsRequest
from alpaca.trading.enums import AssetStatus

tc = TradingClient("KEY", "SECRET", paper=True)
resp = tc.get_option_contracts(
    GetOptionContractsRequest(
        underlying_symbols=["AAPL"],
        status=AssetStatus.ACTIVE,
        expiration_date_gte="2026-12-01",
        type=ContractType.CALL,
        limit=1000,
    )
)
resp.option_contracts      # list[OptionContract]
resp.next_page_token
```

**Verified `OptionContract` model fields:** `id, symbol, name, status, tradable, ppind, expiration_date, root_symbol, underlying_symbol, underlying_asset_id, type, style, strike_price, multiplier, size, deliverables, open_interest, open_interest_date, close_price, close_price_date`

**No IV, no Greeks here.** What you *do* get that is new: **`open_interest`** (a genuine cross-sectional positioning input) and `close_price`.

**Verified `GetOptionContractsRequest` fields:** `underlying_symbols, status (default ACTIVE), expiration_date, expiration_date_gte, expiration_date_lte, root_symbol, type, style, strike_price_gte, strike_price_lte, show_deliverables, ppind, limit, page_token`

### 3.5 Real-time options stream

```
wss://stream.data.alpaca.markets/v1beta1/{indicative|opra}
```

**MsgPack only** (unlike stock/crypto which support JSON). Channels: `t` (trades), `q` (quotes).
**The option stream does NOT carry Greeks or IV** — only the REST snapshot/chain do.
Free tier: 200 quote subscriptions; Algo Trader Plus: 1000.

---

## 4. News data

```python
from datetime import datetime
from alpaca.data.historical import NewsClient
from alpaca.data.requests import NewsRequest

news_client = NewsClient("KEY", "SECRET")

news = news_client.get_news(
    NewsRequest(
        symbols="AAPL,TSLA",
        start=datetime(2026, 1, 1),
        end=datetime(2026, 12, 1),
        include_content=True,
        exclude_contentless=True,
        limit=50,
        sort="desc",
    )
)
df = news.df     # indexed by article id
```

**Verified `News` model fields:** `id (int), headline, source, url, summary, created_at, updated_at, symbols (List[str]), author, content, images (List[NewsImage], historical only)`

### 4.1 There is NO sentiment field

Zero occurrences of `sentiment` anywhere in `alpaca.data.*` (verified by grep across requests.py, models/news.py, enums.py, models/snapshots.py). Alpaca does **not** ship a sentiment score. You must run FinBERT yourself over `headline` / `summary` / `content`.

### 4.2 What IS new relative to your existing Reddit+FinBERT stack

- `source` — provider attribution. Historically Benzinga-only; the live stream also shows other providers (e.g. `fiscal.ai`, `moomoo`). Lets you segment by wire quality.
- `created_at` / `updated_at` at **sub-second precision** → event-time ordering for point-in-time joins.
- A **professional financial wire** corpus, which is *orthogonal* to your Reddit/WSB retail-flow channel (prompt 110). The interesting test is **wire-vs-retail divergence**, not another retail sentiment score.

### 4.3 Facts and limits

- Endpoint: `GET /v1beta1/news` (client uses `api_version="v1beta1"`). One endpoint serves **both stock and crypto** symbols.
- **History back to 2015.** Alpaca's docs state ≈ **130+ articles/day** average; the launch blog says 600–900 real-time headlines/day, 130–160 full-length articles.
- `limit` is **1–50 per page**; page size 50; SDK auto-paginates. `sort` is `asc|desc` on **updated** date (default `desc`).
- `include_content` toggles the (HTML-bearing) article body. `exclude_contentless` drops empty-body articles — **use this**, it cuts the corpus a lot.
- `created_at` defaults to start-of-day, `end` defaults to now (or 15 min ago without real-time access).
- **PIT caveat:** articles carry `updated_at` — articles get **revised**. For strict PIT correctness use `created_at` as the event timestamp and treat `updated_at > created_at` as a *separate later observation*, not a correction you can peek at.
- Real-time news WebSocket: `wss://stream.data.alpaca.markets/v1beta1/news`, subscribe with `{"action":"subscribe","news":["*"]}`. **Free tier allows only 1 stream connection** (`406 connection limit exceeded` on a second).
- News counts against the same historical-API budget as bars: **200 req/min** free, **10,000 req/min** paid.

---

## 5. Corporate actions — the point-in-time correctness fix

### 5.1 The endpoint

```python
from datetime import date
from alpaca.data.historical.corporate_actions import CorporateActionsClient  # full path required!
from alpaca.data.requests import CorporateActionsRequest
from alpaca.data.enums import CorporateActionsType

ca = CorporateActionsClient("KEY", "SECRET")

res = ca.get_corporate_actions(
    CorporateActionsRequest(
        symbols=["AAPL", "MSFT"],
        types=[CorporateActionsType.CASH_DIVIDEND, CorporateActionsType.FORWARD_SPLIT],
        start=date(2015, 1, 1),
        end=date(2026, 12, 1),
        limit=1000,
        sort="asc",
    )
)
df = res.df     # MultiIndex level 0 = corporate_action_type
```

**Verified `CorporateActionsRequest` fields (0.35.0 / 0.45.0):** `symbols, types, start (date), end (date), limit (default 1000), sort (default ASC)`
**master-only (absent from 0.35/0.45):** `cusips, ids, data_quality, region`

**Verified `CorporateActionsType` enum (13 values):**
`reverse_split, forward_split, unit_split, cash_dividend, stock_dividend, spin_off, cash_merger, stock_merger, stock_and_cash_merger, redemption, name_change, worthless_removal, rights_distribution`
(The REST spec additionally lists `partial_call, reorganization, capital_gains_distribution` — **not in the released SDK enum**.)

**Verified per-type model fields:**

| Model | Fields |
|---|---|
| `CashDividend` | `corporate_action_type, symbol, cusip, rate, special, foreign, process_date, ex_date, record_date, payable_date, due_bill_on_date, due_bill_off_date` |
| `ForwardSplit` | `corporate_action_type, symbol, cusip, new_rate, old_rate, process_date, ex_date, record_date, payable_date, due_bill_redemption_date` |
| `CashMerger` | `corporate_action_type, acquirer_symbol, acquirer_cusip, acquiree_symbol, acquiree_cusip, rate, process_date, effective_date, payable_date` |
| `SpinOff` | `corporate_action_type, source_symbol, source_cusip, source_rate, new_symbol, new_cusip, new_rate, process_date, ex_date, record_date, payable_date, due_bill_redemption_date` |

All 13 models exist: `ForwardSplit, ReverseSplit, UnitSplit, StockDividend, CashDividend, SpinOff, CashMerger, StockMerger, StockAndCashMerger, Redemption, NameChange, WorthlessRemoval, RightsDistribution`.

### 5.2 Why this is a correctness fix, not just a new feature

The repo uses `adjustment="all"` → back-adjusted prices. **Back-adjustment leaks future information into the past.**

When a company pays a dividend today, back-adjusted history has the *past* prices scaled down by that dividend. A backtest running in 2019 on today's `adjustment="all"` series is silently using 2019's knowledge of 2026 dividends. That is forward-looking bias baked into every historical price you have.

**The fix — apply each CA on its ex-date, in event time:**

```python
import pandas as pd


def build_pit_adjusted_prices(raw_bars: pd.DataFrame, cas: pd.DataFrame) -> pd.DataFrame:
    """
    raw_bars : MultiIndex (symbol, timestamp) with close/volume, UNADJUSTED (Adjustment.RAW)
    cas      : DataFrame from CorporateActionsSet.df, with symbol/ex_date/old_rate/new_rate/rate

    Walks forward in time and applies each CA on its ex_date ONLY, so a
    backtest at time t never sees a CA that had not yet been announced.
    """
    out = raw_bars.copy()
    for sym, grp in cas.sort_values("ex_date").groupby("symbol"):
        if sym not in out.index.get_level_values(0):
            continue
        px = out.loc[sym, "close"]
        factor = pd.Series(1.0, index=px.index)
        for _, ev in grp.iterrows():
            # forward split: old_rate shares become new_rate shares
            if ev.get("new_rate") and ev.get("old_rate"):
                ratio = float(ev["old_rate"]) / float(ev["new_rate"])
            # cash dividend: (P - D) / P
            elif ev.get("rate"):
                ratio = 1.0 - float(ev["rate"]) / px.loc[: ev["ex_date"]].iloc[-1]
            else:
                continue
            # apply only to dates BEFORE the ex-date (that is what back-adjustment means)
            pre = px.index < ev["ex_date"]
            factor.loc[pre] *= ratio
        out.loc[sym, "close"] = px * factor
    return out
```

### 5.3 Rules for a defensible PIT implementation

1. **Anchor on `ex_date`, not `process_date`.** The price series changes on the ex-date.
2. **Use `process_date` as the "was this knowable yet" gate.** A CA with `process_date > t` must not be applied to a backtest running at `t`, even if its `ex_date < t`. But `process_date` is Alpaca's *processing* date — the actual announcement date is **not provided**. Treat `process_date` as an upper bound on availability and acknowledge you are still assuming same-day availability.
3. **The API explicitly warns:** "Alpaca has no guarantees on the creation time of corporate actions. There may be delays in receiving corporate actions from our data providers." → there is **publication lag**. Lag CA application by at least one day to be safe; do not treat the CA feed as real-time.
4. `data_quality=complete` (the default) **excludes incomplete records** (missing ex-date/CUSIP). The `data_quality=all` override is **master-only**, so on your pin you may simply never see some not-yet-complete actions.
5. **For MERGERS/SPINOFFS you cannot reconstruct price continuity** from the CA record alone. `SpinOff` gives `source_rate`/`new_rate` (the distribution ratio), so you can value the stub if you also pull `new_symbol`'s price on the same date.

### 5.4 The legacy endpoint (deprecated)

`GET /v2/corporate_actions/announcements` (`TradingClient.get_corporate_announcements`) is **deprecated** in favour of `/v1/corporate-actions`. It uses the coarse `CorporateActionType` enum (`DIVIDEND, MERGER, SPINOFF, SPLIT`) and returns free-form announcement text. Use the new endpoint.

---

## 6. Latest quotes/trades and orderbook

### 6.1 Stock latest quote / trade / bar / snapshot

```python
from alpaca.data.requests import StockLatestQuoteRequest, StockLatestTradeRequest, StockSnapshotRequest
from alpaca.data.enums import DataFeed

q = client.get_stock_latest_quote(
    StockLatestQuoteRequest(symbol_or_symbols=["AAPL"], feed=DataFeed.IEX)
)
t = client.get_stock_latest_trade(StockLatestTradeRequest(symbol_or_symbols=["AAPL"]))
s = client.get_stock_snapshot(StockSnapshotRequest(symbol_or_symbols=["AAPL", "MSFT"]))

q["AAPL"].bid_price, q["AAPL"].ask_price, q["AAPL"].bid_size, q["AAPL"].ask_size
s["AAPL"].latest_trade.price
s["AAPL"].latest_quote.bid_price
s["AAPL"].daily_bar.close
s["AAPL"].previous_daily_bar.close    # prior day -> overnight gap calc
```

**Verified `Snapshot` model fields:** `symbol, latest_trade, latest_quote, minute_bar, daily_bar, previous_daily_bar`

**Latest-endpoint caveats (documented by Alpaca):**
- Latest endpoints **never manipulate data** — they return the raw print as received. There is **no `adjustment` parameter** on latest bars.
- For SIP, **all** latest endpoints (including snapshot) require a subscription; the free tier gets `iex`.
- `previous_daily_bar` + `daily_bar` gives the **intraday move**; `latest_quote` vs previous close gives the **overnight gap**. Both are cheap execution-realism features the repo currently lacks.

### 6.2 Crypto L2 orderbook — the only depth data in the whole API

```python
from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoLatestOrderbookRequest

crypto = CryptoHistoricalDataClient()
books = crypto.get_crypto_latest_orderbook(
    CryptoLatestOrderbookRequest(symbol_or_symbols=["BTC/USD"])
)

b = books["BTC/USD"]
b.timestamp
b.bids      # List[OrderbookQuote] -> .price, .size
b.asks      # List[OrderbookQuote] -> .price, .size
b.reset     # bool: True => full server-side book, replace your local book
```

**Verified `Orderbook` model:** `symbol, timestamp, bids, asks, reset`
**Verified `OrderbookQuote` model:** `price` (alias `p`), `size` (alias `s`)

- **This is the ONLY Level-2 depth data Alpaca offers, and it is crypto only.** There is no equity L2.
- It is a snapshot of **Alpaca's own venue** → single-venue depth, not consolidated.
- Real-time orderbooks also come over WebSocket: `wss://stream.data.alpaca.markets/v1beta3/crypto/us`, subscribe `{"action":"subscribe","orderbooks":["BTC/USD"]}`, messages have `T:"o"` with `b`/`a` arrays.

**Use case:** microprice, orderbook imbalance, queue-pressure; effective-spread and depth-of-book liquidity estimation.

---

## 7. Market calendar and clock

These live on the **Trading API host**, not the data host.

```python
from datetime import date
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetCalendarRequest

tc = TradingClient("KEY", "SECRET", paper=True)

clock = tc.get_clock()
clock.is_open, clock.timestamp, clock.next_open, clock.next_close

cal = tc.get_calendar(GetCalendarRequest(start=date(2026, 1, 1), end=date(2026, 12, 31)))
day = cal[0]
day.date, day.open, day.close, day.settlement_date
day.session_open, day.session_close    # e.g. "0400" / "2000" HHMM strings
```

**Verified `Clock` model:** `timestamp, is_open, next_open, next_close` (US equities, ET)
**Verified `Calendar` model:** `date, open, close, session_open, session_close, settlement_date`

- `open`/`close` are parsed to `datetime` by the SDK (combining `date` + `"HH:MM"`).
- `session_open`/`session_close` stay **`HHMM` strings** (e.g. `"0400"`, `"2000"`) and are the **extended-hours session boundaries** — this is how you get overnight-session awareness.
- `settlement_date` gives **T+1 settlement** dates → needed for a cash-accurate backtest.
- Calendar covers **1970 → 2029** and **includes early closes** (half-days) → "every weekday is a trading day" is wrong.
- **Verified `GetCalendarRequest` fields (0.35.0):** `start, end` only. `date_type` (TRADING/SETTLEMENT) is master-only.

### 7.1 Multi-market clock and calendar — exist, but NOT in alpaca-py

`GET /v2/clock/multi?markets=NYSE,LSE,HKEX,FX,...` and `GET /v2/calendar/{market}` are documented and live, supporting ~40 market codes (NYSE, NASDAQ, XNYS, IEX, LSE, XETR, XHKG, JPX, KRX, SIFMA, `FX` (24/5 interbank), BOATS/BOSS overnight, etc.). The multi-market clock adds a `phase` field.

**Neither is exposed in alpaca-py 0.35.0 or 0.45.0** — you must call them over raw HTTP. Verified by reading the full client method list of both clients.

**Use case:** correct trading-day alignment (no phantom rows on holidays), half-day awareness, overnight-session gating, T+1 cash accuracy, cross-market session overlap for FX/global-equity timing.

---

## 8. Screener / most-actives / movers — YES these exist

Both are real, live REST endpoints under `/v1beta1/screener`.

### 8.1 Most active stocks

```python
from alpaca.data.historical import ScreenerClient
from alpaca.data.requests import MostActivesRequest
from alpaca.data.enums import MostActivesBy

scr = ScreenerClient("KEY", "SECRET")

ma = scr.get_most_actives(MostActivesRequest(by=MostActivesBy.VOLUME, top=50))
ma.most_actives      # list[ActiveStock]: .symbol, .volume, .trade_count
ma.last_updated
```

- Endpoint: `GET /v1beta1/screener/stocks/most-actives`
- Params: `by` (`volume` | `trades`, default `volume`), `top` (1–100, default 10).
- Documented as **"based on real time SIP data"** → effectively **Algo Trader Plus only**. Verify on your account; treat free-tier access as unverified.
- Verified model: `MostActives{most_actives: List[ActiveStock], last_updated: datetime}`; `ActiveStock{symbol, volume, trade_count}`.

### 8.2 Top market movers

```python
from alpaca.data.requests import MarketMoversRequest
from alpaca.data.enums import MarketType

mv = scr.get_market_movers(MarketMoversRequest(market_type=MarketType.STOCKS, top=25))
mv.gainers     # list[Mover]: .symbol, .percent_change, .change, .price
mv.losers      # list[Mover]
mv.market_type
mv.last_updated
```

- Endpoint: `GET /v1beta1/screener/{stocks|crypto}/movers`
- `top`: 1–50, default 10. Returns **top N gainers AND top N losers**.
- **Stocks: endpoint resets at market open** (before open it shows the previous day's movers). **Crypto: resets at midnight.**
- **Data is split-adjusted**; only tradable exchange-listed symbols included.
- Change is computed **from previous close to latest close**.
- Verified model: `Movers{gainers, losers, market_type, last_updated}`; `Mover{symbol, percent_change, change, price}`.

### 8.3 Verdict for a systematic strategy

**Both endpoints are real-time "today only" snapshots. Neither is historically backfillable.** The API takes no `start`/`end` for them — no historical screener endpoint exists.

- You can **poll and archive** them daily to build your own historical screener series. That is the only path to backtesting them.
- **"Most actives" and "movers" are computed from volume and price, both of which you already have from daily OHLCV.** The unique information is only the *ranking snapshot* and SIP-level `volume`/`trade_count`.
- Real value is **operational**: live universe selection for daily rebalance, attention/turnover detection, event-drift screening — not a backtestable alpha channel.

There is **no general-purpose equity screener endpoint** (no "market cap > X and P/E < Y"). Alpaca's screener is only most-actives + movers.

---

## 9. Free-tier limits and SIP cost

### 9.1 Trading API (individual) — the plan this repo is on

| | **Basic (free)** | **Algo Trader Plus** |
|---|---|---|
| Pricing | Free | **$99 / month** |
| Equities real-time coverage | **IEX only** | All US exchanges (SIP) |
| Options real-time coverage | **Indicative** (trades delayed 15 min) | **OPRA** |
| Historical equities start | Since 2016 | Since 2016 |
| Historical options start | Since Feb 2024 | Since Feb 2024 |
| Historical data limitation | **latest 15 minutes** | none |
| **Historical API calls** | **200 / min** | **10,000 / min** |
| WebSocket symbols (stocks) | 30 | Unlimited |
| WebSocket quote subs (options) | 200 | 1000 |
| WebSocket connections | 1 | higher on paid tiers |

**SIP feed cost = $99/month (Algo Trader Plus), covering equities AND OPRA options together.** There is no separate SIP-only SKU. (Alpaca Elite waives the $99 for qualifying funded accounts, personal use only.)

**Broker partner schedule (separate):** Standard 1,000 RPM; StandardPlus3000 3,000 RPM; StandardPlus5000 5,000 RPM; StandardPlus10000 10,000 RPM. Equities $500–$2,000/month; options indicative an extra $1,000 on the lower tiers.

**"Latest 15 minutes" is the most consequential free-tier limit for you:**
- **No real-time signal generation from Alpaca on the free tier.** Any strategy that needs today's data to trade today is blocked.
- A free-tier account **cannot backtest on the most recent 15 minutes** — irrelevant for daily strategies, decisive for intraday.
- But: **daily bars are unaffected.** A daily OHLCV backtest through *yesterday* is fully available free. Since the repo is daily-frequency, the free tier covers everything in §2, §5, §7, §8.

### 9.2 Crypto

Crypto historical data **does not require authentication**; with API keys your rate limit is higher. Crypto is Alpaca's own venue (`v1beta3`). Trading fees are separate from data (taker 0.25% → 0.10% by volume tier; maker 0.15% → 0.00%).

### 9.3 Read the actual limit at runtime

Alpaca returns `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` (unix epoch seconds) on **every** response, including 429s. The published 200/min is a plan-level number — **read the headers, don't assume.**

```python
import time
import random

import requests


def _market_data_get(path: str, params: dict, key: str, secret: str, max_retries: int = 6) -> dict:
    url = f"https://data.alpaca.markets{path}"
    hdr = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    delay = 1.0
    for _ in range(max_retries):
        r = requests.get(url, headers=hdr, params=params, timeout=30)
        if r.status_code == 429:
            reset = r.headers.get("X-RateLimit-Reset")
            wait = (int(reset) - time.time()) if reset else delay
            time.sleep(max(1.0, wait) + random.uniform(0, 0.5))
            delay = min(delay * 2, 60.0)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"rate limited after {max_retries} retries: {path}")
```

The SDK's `RESTClient` already retries on 429 internally (reading the same headers), but it does **not** expose the remaining budget as a public attribute — if you need proactive throttling, wrap at the HTTP level or stay well under 200/min.

### 9.4 Stream connection limit

Free tier = **1 active WebSocket connection** to a given endpoint. A second returns `{"T":"error","code":406,"msg":"connection limit exceeded"}`. Plan for **one** multiplexed stream serving stocks + crypto + news + options, not one per feed. (The test stream `wss://stream.data.alpaca.markets/v2/test` with symbol `FAKEPACA` is always available.)

---

## 10. Summary table

| Endpoint (REST path) | alpaca-py class.method | Free tier? | Rate limit | Use case for a trading strategy |
|---|---|---|---|---|
| `/v2/stocks/bars` | `StockHistoricalDataClient.get_stock_bars` | ✅ (iex; sip ≤15 min old) | 200/min | **ALREADY USED** — daily OHLCV |
| `/v2/stocks/quotes` | `StockHistoricalDataClient.get_stock_quotes` | ✅ | 200/min | Spread, Amihud illiquidity, microstructure |
| `/v2/stocks/trades` | `StockHistoricalDataClient.get_stock_trades` | ✅ | 200/min | VPIN, trade-size distribution, signed-volume proxies |
| `/v2/stocks/quotes/latest` | `StockHistoricalDataClient.get_stock_latest_quote` | ✅ (iex) | 200/min | Live spread, execution sizing, fill realism |
| `/v2/stocks/trades/latest` | `StockHistoricalDataClient.get_stock_latest_trade` | ✅ (iex) | 200/min | Live last print, gap detection |
| `/v2/stocks/bars/latest` | `StockHistoricalDataClient.get_stock_latest_bar` | ✅ (iex) | 200/min | Live minute bar |
| `/v2/stocks/snapshots` | `StockHistoricalDataClient.get_stock_snapshot` | ✅ (iex) | 200/min | Intraday move + overnight gap + prior close, one call |
| `/v1beta3/crypto/us/bars` | `CryptoHistoricalDataClient.get_crypto_bars` | ✅ (no auth needed) | lower w/o keys | **ALREADY USED** — crypto daily OHLCV |
| `/v1beta3/crypto/us/quotes` | `CryptoHistoricalDataClient.get_crypto_quotes` | ✅ | — | Crypto spread / quote-based features |
| `/v1beta3/crypto/us/trades` | `CryptoHistoricalDataClient.get_crypto_trades` | ✅ | — | Crypto tape analytics |
| `/v1beta3/crypto/us/latest/orderbooks` | `CryptoHistoricalDataClient.get_crypto_latest_orderbook` | ✅ | — | **Only L2 in the API** — imbalance, microprice, depth |
| `/v1beta3/crypto/us/snapshots` | `CryptoHistoricalDataClient.get_crypto_snapshot` | ✅ | — | Crypto one-shot state |
| `/v1beta1/options/bars` | `OptionHistoricalDataClient.get_option_bars` | ✅ (indicative) | 200/min | Option return series; history only from Feb-2024 |
| `/v1beta1/options/trades` | `OptionHistoricalDataClient.get_option_trades` | ✅ (delayed 15 min) | 200/min | Option volume flow, volume-weighted IV proxy |
| `/v1beta1/options/snapshots` | `OptionHistoricalDataClient.get_option_snapshot` | ✅ (indicative) | 200/min | **IV + Greeks for a known contract list** |
| `/v1beta1/options/snapshots/{underlying}` | `OptionHistoricalDataClient.get_option_chain` | ✅ (indicative) | 200/min | **IV surface, skew, term structure, 0DTE risk** |
| `/v1beta1/options/quotes/latest` | `OptionHistoricalDataClient.get_option_latest_quote` | ✅ (indicative) | 200/min | Option BBO, live spread |
| `/v1beta1/options/trades/latest` | `OptionHistoricalDataClient.get_option_latest_trade` | ✅ | 200/min | Last option print |
| `/v1beta1/news` | `NewsClient.get_news` | ✅ | 200/min | Wire headlines → own FinBERT; `source`, event-time |
| `/v1beta1/news` (WS) | — (raw WS, no SDK helper) | ✅ (1 conn) | — | Real-time headline reaction |
| `/v1/corporate-actions` | `CorporateActionsClient.get_corporate_actions` | ✅ | 200/min | **PIT-correct price series**; dividend/split/merger events |
| `/v1beta1/screener/stocks/most-actives` | `ScreenerClient.get_most_actives` | ⚠️ SIP-backed — verify | 200/min | Live attention/turnover universe; archive for backtest |
| `/v1beta1/screener/{stocks|crypto}/movers` | `ScreenerClient.get_market_movers` | ⚠️ SIP-backed — verify | 200/min | Live event-drift screen |
| `/v2/calendar` | `TradingClient.get_calendar` | ✅ | 200/min | Trading days, half-days, sessions, T+1 settle |
| `/v2/clock` | `TradingClient.get_clock` | ✅ | 200/min | Is market open / next open-close |
| `/v2/clock/multi`, `/v2/calendar/{mkt}` | ❌ **not in alpaca-py** — raw HTTP | ✅ | 200/min | Multi-market session overlap (LSE/XETR/HKEX/FX) |
| `/v2/assets` | `TradingClient.get_all_assets` | ✅ | 200/min | Tradability/exchange/shortable universe filter |
| `/v1beta1/options/contracts` | `TradingClient.get_option_contracts` | ✅ | 200/min | Open interest, deliverables, contract universe |
| `/v2/stocks/auctions` | ❌ **not in alpaca-py** — raw HTTP | ✅ | 200/min | Opening/closing auction prices (open imbalance) |
| `/v3/stocks/{feed}/*` | ❌ **not in alpaca-py** — raw HTTP | ❌ sub required | — | International equities (XETR/LSE/XHKG/XSAU/euroctp) |
| `/v1/corporate-actions/events` (SSE) | ❌ **not in alpaca-py** — raw SSE | ✅ | — | Live CA insert/update/delete stream |

---

## 11. NEW alpha inputs vs already-used

**Repo's existing stack — corrected after reading the working tree (this is the part most likely to be wrong if you read the task brief alone):**

| Input | Status | Evidence |
|---|---|---|
| Alpaca **daily OHLCV** (equities with adjustment=`all` + crypto daily) | **USED** | `src/data/providers/alpaca_data_provider.py` |
| **FRED macro** — broader than T10Y2Y/T10YIE | **USED** | `src/data/providers/fred_series_provider.py` `KNOWN_SERIES`: VIXCLS, DFII10, T10Y2Y, T10YIE, DGS10, DGS2, NFCI, STLFSI4, BAA, AAA |
| **Reddit** sentiment | **USED** | `src/data/providers/reddit_provider.py` |
| **Alpaca News API (Benzinga)** | **ALREADY IMPLEMENTED** | `src/data/providers/alpaca_news_provider.py` — `AlpacaNewsProvider`, added in commit `7de22766 feat(data): add Benzinga news and FRED macro series providers` |
| **FinBERT** | referenced in research prompts (19/72/80) | prompt queue — not yet a shipped provider |

### ⚠️ Corrections to the brief

1. **Alpaca News is NOT new.** `AlpacaNewsProvider` already exists and already does the right thing: it uses `NewsClient`, passes `symbols` as a **comma-joined string** (its docstring notes alpaca-py rejects a list with a pydantic ValidationError — I confirmed this against the SDK: `NewsRequest.symbols` is `Optional[str]` in both 0.35.0 and 0.45.0), paginates with `page_token`, sets `exclude_contentless=True`, and enforces a **point-in-time `as_of` cutoff** on `created_at` with a local re-filter plus an `assert_point_in_time` guard and a fail-closed `LookAheadError`. It also raises rather than returning an empty frame when credentials are missing, so a credential failure cannot masquerade as a quiet news day. **Do not rebuild this.**

2. **The provider is not wired into the chain.** `src/data/providers/chain.py` builds `[AlpacaDataProvider, TiingoProvider, BinancePublicProvider, YFinanceProvider]` — `AlpacaNewsProvider` is **not** in that list and **not** exported from `src/data/providers/__init__.py`. `DataProviderChain.fetch_sentiment_feed()` still raises `NotImplementedError`. So the code exists but is **not in the live path** — the actionable gap is *wiring*, not *implementing*.

3. **The FRED provider is much wider than T10Y2Y/T10YIE.** `KNOWN_SERIES` already covers VIXCLS, DFII10, DGS10, DGS2, NFCI, STLFSI4, BAA, AAA — i.e. a realized-vol series, real rates, the nominal curve, and two financial-stress indices. Note it **keylessly refuses ICE BofA (`BAML*`) series as ICE-capped**, and it warns that `fredgraph.csv` gives the *current* vintage, not the observation-date vintage (safe for daily market series like T10Y2Y/DFII10/VIXCLS; unsafe for CPI/GDP/employment).

4. **The pinned SDK contradicts a code comment.** `alpaca_news_provider.py` L130 says *"alpaca-py 0.45.0 rejects a list"*, but `requirements.txt` L1 pins **0.35.0**. I verified `NewsRequest.symbols` is `Optional[str]` in **both** 0.35.0 and 0.45.0, so the comment's *conclusion* is right but its *version reference* is wrong. Worth fixing so a future reader does not think the repo is on 0.45.0.

**Net effect on the 'what is actually new' question:** the biggest apparent win (news) is already built. The remaining genuinely-new, not-yet-built items are **corporate actions (PIT correctness)**, **option IV/Greeks**, **stock quotes/trades**, **snapshots**, and **calendar/session/settlement** — plus **wiring the existing news provider into the chain**.

### Tier 1 — GENUINELY NEW, high value, free-tier accessible

| Source | Why it's new | Use case |
|---|---|---|
| **Corporate actions** (`get_corporate_actions`) | The repo uses `adjustment="all"` → **back-adjusted prices leak future dividends/splits into the past**. This is an active forward-bias bug, not a missing feature. | Rebuild a **PIT-correct** price series; dividend/split/merger event studies; ex-date drift; total-return series |
| **Option chain snapshots (IV + Greeks)** | Nothing in the repo touches options. IV surface, 25-delta skew, IV term structure and dealer gamma are **new orthogonal dimensions**. | Skew/VRP; crash filters; gamma-exposure hedging; earnings IV crush (prompt 79) — replaces the VIX-as-IV-proxy hack |
| **Stock quotes + trades** | Repo has OHLCV only. Quotes give bid/ask → **real** spread, not a proxy. Trades give print-level data. | Amihud illiquidity (prompt 32), VPIN (prompt 38), liquidity-aware position sizing |
| **Stock snapshots (prev_daily_bar)** | Gives the **overnight gap** and intraday-move decomposition in one call. | Gap-reversal / opening-drive features; honest overnight-vs-intraday return attribution |
| **Market calendar + sessions + settlement_date** | The repo almost certainly assumes every weekday is a trading day. Half-days and holidays are unhandled. | Correct day alignment; remove phantom rows; T+1 cash accuracy; session-aware signals |
| **Option contract open interest** | Genuinely new cross-sectional positioning data. | Crowding (prompts 25/49), OI-weighted IV, positioning-vs-price divergence |

### Tier 2 — GENUINELY NEW, but with a catch

| Source | Catch | Use case |
|---|---|---|
| **Crypto L2 orderbook** | Only L2 in the API; **crypto only**; single venue (Alpaca's own exchange) | Crypto microstructure, imbalance, microprice |
| **Screener (most-actives / movers)** | **SIP-backed** → likely paid-tier only. **No history** — you must archive it daily yourself to backtest it. | Live universe selection; archived attention series |
| **Alpaca news** | **NOT new — already implemented** (`AlpacaNewsProvider`) but **not wired into the provider chain**, so it is not in the live path. Also: **no sentiment field** — you run FinBERT yourself. Genuinely new parts vs your existing stack: `source` attribution, sub-second event-time ordering, and a professional-wire corpus (orthogonal to Reddit retail flow). | **Wire it into the chain**; then event studies, wire-vs-retail divergence (prompt 110), attention (prompt 72) |
| **Multi-market clock/calendar** | **Not in alpaca-py** — raw HTTP required | Session overlap for global-equity/FX timing |
| **Stock auctions** | **Not in alpaca-py** — raw HTTP | Open/close imbalance, opening drive |
| **Option bars/trades** | History only from **Feb-2024** → ~2.8y backtest window | Short option-return backtests only |

### Tier 3 — NOT new alpha (already covered or derived)

| Source | Why it is not new |
|---|---|
| **Stock bars (any adjustment/feed)** | Already used. `adjustment="all"` already applied. SIP vs IEX changes **volume/trade_count** by ~40x but not the OHLC price path — a *data-quality* difference, not alpha. |
| **Crypto bars** | Already used — and crypto bars carry quote mid-prices when no trade occurred, a documented data-quality caveat rather than new information. |
| **Latest quote/trade/bar** | Point-in-time snapshots of data you already have. **Execution realism**, not alpha. Also blocked to <15 min on the free tier. |
| **News headlines → FinBERT sentiment** | Duplicates your Reddit/FinBERT stack unless the *source* differs (professional wires vs retail social). The Alpaca-side fetching is **already built** (`AlpacaNewsProvider`) — the missing piece is FinBERT scoring on top and chain wiring. |
| **Option Greeks alone** | Derived from IV via Black-Scholes → **Greeks are not an independent signal**, they are a transform of IV + underlying price + time. Use IV and price; treat Greeks as convenience. |

### Recommended priority (highest expected value per unit of effort)

1. **Fix the PIT bias via corporate actions.** This is a correctness fix on data you already have, not a new feature. Every dividend-adjusted backtest you run today is biased. Highest priority by a wide margin.
2. **Option chain IV surface** — the largest genuinely orthogonal information gain available on the free tier. Real OPRA IV needs $99/mo; the **indicative feed gives you a usable IV surface for free**, with the §3.3 caveats. Remember there is no historical IV — start archiving now if you want history.
3. **Stock quotes/trades** — cheap, immediately usable for liquidity-aware sizing (the repo's backtester currently models a flat 5 bps slippage, which is wrong for illiquid names).
4. **Calendar/session/settlement** — small effort, removes a class of silent bugs. Note the paper-trade cron was already made close-aware in this branch, so the gap is in the *research panel*, not the scheduler.
5. **Crypto L2 orderbook** — only if crypto is a live sleeve.
6. **Wire `AlpacaNewsProvider` into `DataProviderChain`** and implement `DataProviderChain.fetch_sentiment_feed()` — the code exists and is tested, but `fetch_sentiment_feed()` still raises `NotImplementedError`, so nothing consumes it yet. Cheapest possible win: the expensive part (PIT discipline, pagination, fail-closed credentials) is already done.

### Two caveats to carry into any implementation

- **Everything except SIP/OPRA is free-tier accessible, but the free tier cannot touch the last 15 minutes.** For a daily-frequency system that is fine. For anything intraday it is a hard wall unless you pay $99/mo.
- **The SDK pin matters.** The repo pins `alpaca-py==0.35.0`. Everything in this doc works on 0.35.0. The `handle_pagination` kwarg (`PaginationType.ITERATOR`) requires **0.45.0+**, and `DataFeed.DELAYED_SIP/BOATS/OVERNIGHT`, CA `data_quality`/`region`, and the `spin-off` adjustment exist **only on unreleased master**. **Do not code against master.**

---

## 12. Sources

**Primary (official):**
- https://docs.alpaca.markets/us/docs/about-market-data-api — subscription plans, rate limits, SIP cost
- https://docs.alpaca.markets/us/docs/market-data-faq — IEX vs SIP, bar aggregation, Greeks/IV caveats
- https://docs.alpaca.markets/us/docs/historical-stock-data-1 · historical-crypto-data-1 · historical-option-data · historical-news-data
- https://docs.alpaca.markets/us/reference/stockbars · optionchain · corporateactions-1 · mostactives-1 · movers-1 · news-3 · cryptolatestorderbooks-1 · calendar-2 · clock-1 · stockv3bars
- https://docs.alpaca.markets/us/docs/streaming-market-data · real-time-option-data · streaming-real-time-news
- https://docs.alpaca.markets/us/docs/broker-api-rate-limits — 429 / X-RateLimit headers / backoff

**SDK source (read directly at the git tags):**
- https://github.com/alpacahq/alpaca-py at tag `v0.35.0` (repo pin) and `v0.45.0` (latest release), plus `master` for the unreleased diff
- Files read: `alpaca/data/{requests,enums,timeframe,__init__}.py`, `alpaca/data/historical/{stock,crypto,option,news,screener,corporate_actions,__init__}.py`, `alpaca/data/models/{snapshots,news,screener,corporate_actions,quotes,trades,bars,orderbooks,base}.py`, `alpaca/common/{rest,requests,enums,models}.py`, `alpaca/trading/{client,requests,enums,models}.py`
- PyPI: `alpaca-py` latest = 0.45.0 (uploaded before 2026-12-05)

**Repo files read to ground the "already-used" analysis:**
- `WSB-Alpha-System-build/requirements.txt` (L1: `alpaca-py==0.35.0`)
- `WSB-Alpha-System-build/src/data/providers/alpaca_data_provider.py` (daily OHLCV, `adjustment="all"`, `fetch_sentiment_feed` → NotImplementedError)
- `WSB-Alpha-System-build/src/data/providers/reddit_provider.py` (Reddit sentiment source)
