"""Offline statistics for one manually selected sample of asking prices."""

from datetime import datetime
from fractions import Fraction
from sys import float_info
from statistics import median, quantiles


def _label(record, key):
    value = record.get(key)
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"Provide a non-empty {key}")
    return value.strip()


def listing_report(sample):
    fields = {"league", "currency", "observed_at", "filters", "selection", "listings"}
    if not isinstance(sample, dict) or set(sample) != fields:
        raise ValueError("Expected one sample with " + ", ".join(sorted(fields)))
    report = {key: _label(sample, key) for key in sorted(fields - {"listings"})}
    stamp = report["observed_at"]
    if not stamp.endswith("Z") or "T" not in stamp:
        raise ValueError("Use a UTC observation time such as 2026-01-01T12:00Z")
    datetime.fromisoformat(stamp)
    if report["selection"] not in ("cheapest", "manual"):
        raise ValueError("Selection must be cheapest or manual")
    if not isinstance(sample["listings"], list):
        raise ValueError("Expected a list of offers")

    prices = []
    sellers = set()
    ids = set()
    for row in sample["listings"]:
        if not isinstance(row, dict) or set(row) != {"id", "seller", "price"}:
            raise ValueError("Each listing requires only id, seller and price")
        key = _label(row, "id")
        if key in ids:
            raise ValueError(f"Duplicate listing ID {key}")
        ids.add(key)
        sellers.add(_label(row, "seller").casefold())
        price = row["price"]
        if type(price) not in (int, float) or not 0 < price <= float_info.max:
            raise ValueError("Expected a positive finite asking price")
        prices.append(Fraction(price))

    q1 = q3 = middle = None
    if prices:
        middle = float(median(prices))
    if len(prices) >= 2:
        q1, _, q3 = map(float, quantiles(prices, n=4, method="inclusive"))
    return dict(report, listing_count=len(prices), seller_count=len(sellers),
                asking_median=middle, asking_q1=q1, asking_q3=q3,
                sale_price=None, confidence="low" if prices else "unavailable")


def listing_summary(report):
    lines = [
        f"{report['league']} | {report['observed_at']} | {report['filters']}",
        f"{report['listing_count']} listings from {report['seller_count']} sellers",
        f"Selection: {report['selection']} | Confidence: {report['confidence']}",
    ]
    if report["selection"] == "cheapest":
        lines.append("Cheapest offers only. This sample favors low prices.")
    if report["asking_median"] is None:
        lines.append("Asking price unknown.")
    else:
        lines.append(f"Median asking price: {report['asking_median']:g} {report['currency']}")
        if report["asking_q1"] is not None:
            lines.append(f"Q1 to Q3: {report['asking_q1']:g} to {report['asking_q3']:g} {report['currency']}")
    return "\n".join(lines + ["Sale price unknown."])
