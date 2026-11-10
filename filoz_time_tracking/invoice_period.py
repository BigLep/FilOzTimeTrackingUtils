"""Single source of truth for which dates an invoice label covers.

An invoice label is ``YYYY-M`` and names the month in which the invoice is submitted.

Cadence history:

* Up to and including ``2026-11``: the 10th of the previous month through the 9th of the label month
  (``2026-11`` is Oct 10 to Nov 9).
* ``2026-12``: Nov 10 to Nov 30, a short transition invoice submitted Dec 1. FilOz ops moved to
  calendar-month billing because Toku only accepts hours already worked.
* ``2027-1`` onward: the whole previous calendar month (``2027-1`` is Dec 1 to Dec 31).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

INVOICE_RE = re.compile(r"^(\d{4})-(\d{1,2})$")

# First day billed under the calendar-month cadence's transition invoice.
TRANSITION_START = date(2026, 11, 10)
# Last label that still uses the 10th-to-9th period.
LAST_LEGACY_LABEL = (2026, 11)
# First label that bills the whole previous calendar month.
FIRST_CALENDAR_LABEL = (2027, 1)


@dataclass(frozen=True)
class InvoicePeriod:
    start: date
    end: date
    legacy: bool  # True for the 10th-to-9th cadence


def parse_invoice(invoice: str) -> tuple[int, int]:
    """Parse ``YYYY-M`` or ``YYYY-MM`` into ``(year, month)``."""
    match = INVOICE_RE.match(invoice.strip())
    if not match:
        raise ValueError(f"--invoice must be YYYY-M or YYYY-MM (got: {invoice!r})")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValueError("Invoice month must be between 1 and 12.")
    return year, month


def _previous_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def invoice_period(year: int, month: int) -> InvoicePeriod:
    """Return the billing period for the invoice labelled ``year-month``."""
    prev_year, prev_month = _previous_month(year, month)
    if (year, month) <= LAST_LEGACY_LABEL:
        return InvoicePeriod(date(prev_year, prev_month, 10), date(year, month, 9), legacy=True)

    end = date(year, month, 1) - timedelta(days=1)  # last day of the previous month
    if (year, month) < FIRST_CALENDAR_LABEL:
        start = TRANSITION_START
    else:
        start = date(prev_year, prev_month, 1)
    return InvoicePeriod(start, end, legacy=False)


def toku_key(day: date) -> str:
    """Invoice label (``YYYY-MM``) that a worked day is billed under.

    Mirrors the ``Toku Invoice`` column formula in the tracking sheet.
    """
    first = date(day.year, day.month, 1)
    if day >= TRANSITION_START or day.day > 9:
        year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
        first = date(year, month, 1)
    return f"{first.year}-{first.month:02d}"
