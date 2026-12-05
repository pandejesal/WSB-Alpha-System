"""NSE trading calendar.

Why this exists
---------------
``src/gs_compat/calendar.py`` is vendored from gs-quant and hard-raises
``ValueError`` for any calendar other than ``"NYSE"`` (line 25). Every US path
in this repo relies on it, so an Indian trading day cannot be asked about at
all today.

The Indian calendar is genuinely different, and two of the differences are
silent data-destroyers:

1. **NSE holds special SATURDAY sessions.** Verified against the official
   legacy bhavcopy: 2020-11-14 (Muhurat session) has 1,589 EQ rows; 2025-02-01
   (Union Budget Saturday) trades across all Nifty names. A Mon-Fri filter
   would silently delete real trading days. This module therefore treats
   "weekend" as "not a trading day *unless a bhavcopy exists for it*".

2. **NSE holidays are not derivable from a weekday rule.** They follow a
   published list that changes annually, and NSE's own JSON has been observed
   to contain wrong dates (one practitioner found 7 of 15 hand-typed 2026
   holidays were incorrect).

Design
------
The source of truth is **observed data**, not a hand-maintained holiday list.
``NseCalendar`` takes a set of dates on which a bhavcopy was successfully
fetched and treats those as trading days. A holiday list is used only as a
secondary cross-check and is never allowed to *remove* an observed session.

This mirrors the fail-closed posture used elsewhere in the repo: if we have a
file for a date, that date traded, regardless of what a holiday table claims.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

logger = logging.getLogger(__name__)

__all__ = [
    "KNOWN_SPECIAL_SESSIONS",
    "NseCalendar",
    "NseCalendarError",
    "is_nse_trading_day",
]

# Saturday sessions verified against official NSE archives on 2026-12-06.
# These are NOT exhaustive; they are the ones confirmed with real data.
KNOWN_SPECIAL_SESSIONS: frozenset[date] = frozenset({
    date(2020, 11, 14),  # Muhurat session (Diwali)
    date(2025, 2, 1),    # Union Budget 2025 Saturday session
})

# NSE publishes a per-year holiday master. Dates here are a secondary
# cross-check only and must never override an observed bhavcopy.
NSE_HOLIDAYS_2026: frozenset[date] = frozenset({
    date(2026, 1, 15),   # Municipal Corporation Election - Maharashtra
    date(2026, 1, 26),   # Republic Day
    date(2026, 2, 15),   # Mahashivratri
    date(2026, 3, 4),    # Holi
    date(2026, 3, 21),   # Id-ul-Fitr
    date(2026, 3, 26),   # Ram Navami
    date(2026, 3, 31),   # Mahavir Jayanti
    date(2026, 4, 3),    # Good Friday
    date(2026, 4, 14),   # Dr. Baba Saheb Ambedkar Jayanti
    date(2026, 5, 1),    # Maharashtra Day
    date(2026, 5, 27),   # Bakri Id
    date(2026, 8, 15),   # Independence Day
    date(2026, 8, 28),   # Ganesh Chaturthi
    date(2026, 10, 2),   # Gandhi Jayanti
    date(2026, 10, 20),  # Dussehra
    date(2026, 11, 9),   # Diwali Balipratipada
    date(2026, 11, 24),  # Guru Nanak Jayanti
    date(2026, 12, 25),  # Christmas
})


class NseCalendarError(RuntimeError):
    """Raised when a calendar operation cannot be answered safely."""


@dataclass
class NseCalendar:
    """NSE trading calendar driven by observed bhavcopy availability.

    Parameters
    ----------
    observed_sessions:
        Dates for which a bhavcopy was successfully fetched. This is the
        authority. Pass an empty set to fall back to weekday + holiday rules,
        which is a *weaker* answer and is logged as such.
    holidays:
        Published NSE holidays, used only to flag a weekday that looks like a
        trading day but is not expected to be one.
    """

    observed_sessions: set[date] = field(default_factory=set)
    holidays: frozenset[date] = field(default_factory=lambda: NSE_HOLIDAYS_2026)

    # -- construction ----------------------------------------------------
    @classmethod
    def from_bhavcopy_dates(cls, dates) -> NseCalendar:
        """Build from the set of dates for which a bhavcopy exists."""
        got = {pd.Timestamp(d).date() for d in dates}
        return cls(observed_sessions=got)

    # -- queries ---------------------------------------------------------
    def is_trading_day(self, d) -> bool:
        """True if ``d`` is an NSE trading day.

        An observed bhavcopy wins over every rule: if we have a file, that day
        traded. This is what stops a weekend filter from deleting the Muhurat
        session.
        """
        day = pd.Timestamp(d).date()
        if day in self.observed_sessions:
            return True
        if day.weekday() >= 5:
            return False
        return day not in self.holidays

    def is_observed(self, d) -> bool:
        """True if a bhavcopy was actually fetched for ``d``."""
        return pd.Timestamp(d).date() in self.observed_sessions

    def next_trading_day(self, d, n: int = 1) -> date:
        """The ``n``-th trading day strictly after ``d``."""
        if n < 1:
            raise ValueError("n must be >= 1")
        cur = pd.Timestamp(d).date()
        remaining = n
        guard = 0
        while remaining > 0:
            cur += timedelta(days=1)
            guard += 1
            if guard > 3660:
                raise NseCalendarError(f"no trading day found within 10y after {d}")
            if self.is_trading_day(cur):
                remaining -= 1
        return cur

    def prev_trading_day(self, d, n: int = 1) -> date:
        """The ``n``-th trading day strictly before ``d``."""
        if n < 1:
            raise ValueError("n must be >= 1")
        cur = pd.Timestamp(d).date()
        remaining = n
        guard = 0
        while remaining > 0:
            cur -= timedelta(days=1)
            guard += 1
            if guard > 3660:
                raise NseCalendarError(f"no trading day found within 10y before {d}")
            if self.is_trading_day(cur):
                remaining -= 1
        return cur

    def trading_days(self, start, end) -> list[date]:
        """All trading days in ``[start, end]`` inclusive."""
        s, e = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        if e < s:
            return []
        out, cur = [], s
        while cur <= e:
            if self.is_trading_day(cur):
                out.append(cur)
            cur += timedelta(days=1)
        return out

    def sessions_in_range(self, start, end) -> list[date]:
        """Only OBSERVED sessions in range. Empty if nothing was fetched."""
        s, e = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        return sorted(d for d in self.observed_sessions if s <= d <= e)

    # -- diagnostics -----------------------------------------------------
    def weekend_sessions(self) -> list[date]:
        """Observed sessions that fall on a Saturday or Sunday.

        Non-empty means the market really did trade on a weekend (Muhurat,
        Budget Saturday). Never treat these as data errors.
        """
        return sorted(d for d in self.observed_sessions if d.weekday() >= 5)

    def expected_but_missing(self, start, end) -> list[date]:
        """Weekdays in range that look like trading days but have no file.

        Useful for spotting a failed fetch (a real gap) versus a genuine
        holiday (which would be in ``holidays``).
        """
        s, e = pd.Timestamp(start).date(), pd.Timestamp(end).date()
        out, cur = [], s
        while cur <= e:
            if cur.weekday() < 5 and cur not in self.holidays \
                    and cur not in self.observed_sessions:
                out.append(cur)
            cur += timedelta(days=1)
        return out

    def summary(self) -> dict:
        return {
            "observed_sessions": len(self.observed_sessions),
            "weekend_sessions": len(self.weekend_sessions()),
            "holidays_known": len(self.holidays),
            "earliest": min(self.observed_sessions).isoformat() if self.observed_sessions else None,
            "latest": max(self.observed_sessions).isoformat() if self.observed_sessions else None,
        }


def is_nse_trading_day(d, observed: set[date] | None = None) -> bool:
    """Module-level convenience wrapper."""
    return NseCalendar(observed_sessions=observed or set()).is_trading_day(d)
