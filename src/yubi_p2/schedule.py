"""Coupon schedule generation (backward from maturity, end-of-month aware)."""
from __future__ import annotations
from calendar import monthrange
from datetime import date


def _is_eom(d: date) -> bool:
    return d.day == monthrange(d.year, d.month)[1]


def shift_months(anchor: date, months: int, eom: bool) -> date:
    idx = anchor.year * 12 + (anchor.month - 1) + months
    y, m = divmod(idx, 12)
    m += 1
    last = monthrange(y, m)[1]
    return date(y, m, last if eom else min(anchor.day, last))


def coupon_dates(maturity: date, freq: int, settle: date) -> tuple[date, list[date]]:
    """Return (previous coupon date <= settle, future coupon dates > settle incl. maturity)."""
    if freq not in (1, 2, 4, 12):
        raise ValueError("freq must be 1, 2, 4 or 12")
    if settle >= maturity:
        raise ValueError("settlement must be before maturity")
    step, eom = 12 // freq, _is_eom(maturity)
    k, future = 0, []
    while True:
        d = shift_months(maturity, -k * step, eom)
        if d <= settle:
            return d, future[::-1]
        future.append(d)
        k += 1
