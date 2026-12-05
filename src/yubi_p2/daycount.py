"""Day-count conventions. All functions are pure and deterministic."""
from __future__ import annotations
from calendar import isleap, monthrange
from datetime import date


def _last_feb(d: date) -> bool:
    return d.month == 2 and d.day == monthrange(d.year, 2)[1]


def days_30_360_us(d1: date, d2: date) -> int:
    a, b = d1.day, d2.day
    if _last_feb(d1) and _last_feb(d2):
        b = 30
    if _last_feb(d1):
        a = 30
    if b == 31 and a >= 30:
        b = 30
    if a == 31:
        a = 30
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def days_30e_360(d1: date, d2: date) -> int:
    a, b = min(d1.day, 30), min(d2.day, 30)
    return 360 * (d2.year - d1.year) + 30 * (d2.month - d1.month) + (b - a)


def _act_act_isda(d1: date, d2: date) -> float:
    if d2 < d1:
        return -_act_act_isda(d2, d1)
    if d1.year == d2.year:
        return (d2 - d1).days / (366 if isleap(d1.year) else 365)
    tail1 = (date(d1.year + 1, 1, 1) - d1).days / (366 if isleap(d1.year) else 365)
    tail2 = (d2 - date(d2.year, 1, 1)).days / (366 if isleap(d2.year) else 365)
    return tail1 + (d2.year - d1.year - 1) + tail2


CONVENTIONS = ("30/360", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT")


def year_fraction(d1: date, d2: date, convention: str) -> float:
    if convention == "30/360":
        return days_30_360_us(d1, d2) / 360.0
    if convention == "30E/360":
        return days_30e_360(d1, d2) / 360.0
    if convention == "ACT/360":
        return (d2 - d1).days / 360.0
    if convention == "ACT/365F":
        return (d2 - d1).days / 365.0
    if convention == "ACT/ACT":
        return _act_act_isda(d1, d2)
    raise ValueError(f"unknown day-count convention: {convention!r}")
