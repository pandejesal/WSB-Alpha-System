# VRP Thread: Reconfiguration Premium Brief — 2026-09-12 (loop #12)

Second uncovered-thread loop (PEAD was #11). Two query lessons first:
- `cat:q-fin.PM + "quality factor"` → 0 hits; `all:"quality minus junk"` →
  0 hits. Quality-factor literature is effectively absent from arXiv under
  its standard names (it lives in journals/SSRN, not q-fin) — record so the
  queue stops searching arXiv for it. SSRN lane is a future option.
- Working VRP query: `all:"variance risk premium" AND cat:q-fin.PR` → 3 hits.

## Lead paper (abstract-level — PDF-only, cf. loop #9 coverage rule)

`abs/2608.20020` — "The Reconfiguration Premium" (Aug 2026, 33pp, replication
code linked). ar5iv has no HTML rendering (5,079 chars abs chrome), so this
brief is abstract-level:
- Measure: mean-squared-sine of principal angles between subdominant
  eigenspaces of consecutive 12-month S&P 500 correlation matrices — the rate
  at which the market's co-movement map gets redrawn. Typical month: a fifth
  rewritten, four-fifths carried forward.
- Priced: couples to aggregate VRP at t = 5.40; no level measure correlates
  above 0.32; implied-correlation surface spans at most 6.7% of it. Only the
  PERSISTENT component is priced — premium compensates pace of revision, not
  distance traveled.
- Mechanism (prepayment): implied variance rises on impact, realized vol
  follows 2–3 quarters later (simulated-null p < 0.03, h = 1–9), premium
  converges as it arrives.
- Three pre-registered boundaries HELD: no timing alpha, no crash protection,
  downside version inseparable from intensity. Authors refuse three natural
  overclaims in advance — the loop #5/#8 honesty standard, practiced.

## Relevance to Default Project

- Kelly/VRP thread input: VRP is not one number — the reconfiguration rate
  is an unspanned dimension (orthogonal to implied correlation). If any
  family conditions on VRP level alone, this paper says a fifth of the
  structure it assumes turns over monthly. Candidate feature: persistent
  component of correlation-eigenspace rotation as a regime/vol conditioner.
- Pre-registration as method: three boundaries declared AND held. Cite this
  as the template when our hunt factory pre-registers strategy claims
  (loop #5's gate diff asked for claim-exclusion machinery — this is what
  good looks like in the wild).
- Scope discipline: "no timing alpha, no crash protection" — the premium is
  rent on exposure held through map revision, not a signal. Do not build a
  timing family on it; consider it as a risk overlay input.
- Other two hits (abstract-level, lower priority): state-dependent VRP in
  Markov-switching Realized GARCH option pricing (2112.05308 — pairs with the
  SJM-vs-HMM regime notes from #9); tail-risk premia drivers with momentum
  dominating skew/kurtosis premia (1602.00865 — momentum-everywhere evidence
  for the us_momentum thesis).

## Repro (discovery query)

    # https://export.arxiv.org/api/query?search_query=all:%22variance+risk+premium%22+AND+cat:q-fin.PR&sortBy=submittedDate&sortOrder=descending&max_results=10

Environment: Python 3.11.15, scrapling 0.4.15, 2026-09-12.
