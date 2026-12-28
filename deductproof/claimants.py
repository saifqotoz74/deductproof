"""Repeat-claimant detection: the same diner claiming the same thing, weekly."""
from __future__ import annotations

from datetime import datetime

REPEAT_MIN_EVENTS = 3


def clusters(conn, min_events: int = REPEAT_MIN_EVENTS) -> list[dict]:
    rows = conn.execute(
        """SELECT o.claimant_key, o.customer, o.address, COUNT(DISTINCT o.id) AS orders,
                  COUNT(d.id) AS events, SUM(CASE WHEN d.type IN ('error_charge','refund') THEN 1 ELSE 0 END) AS claims,
                  ROUND(SUM(CASE WHEN d.contestable = 1 THEN -d.amount ELSE 0 END), 2) AS contested_value,
                  MIN(o.placed_at) AS first_seen, MAX(o.placed_at) AS last_seen,
                  GROUP_CONCAT(DISTINCT o.order_id) AS order_ids
           FROM orders o
           JOIN deductions d ON d.order_id = o.id
           WHERE o.claimant_key IS NOT NULL
           GROUP BY o.claimant_key
           HAVING claims >= ?
           ORDER BY contested_value DESC""",
        (min_events,),
    ).fetchall()
    out = []
    for r in rows:
        first = r["first_seen"] or ""
        last = r["last_seen"] or ""
        try:
            span_days = (datetime.fromisoformat(last) - datetime.fromisoformat(first)).days
        except ValueError:
            span_days = 0
        out.append({
            "key": r["claimant_key"],
            "customer": r["customer"],
            "address": r["address"],
            "orders": r["orders"],
            "claims": r["claims"],
            "contested_value": round(r["contested_value"] or 0, 2),
            "first_seen": first,
            "last_seen": last,
            "span_days": span_days,
            "order_ids": (r["order_ids"] or "").split(",")[:12],
            "pattern": "repeat claimant" if r["claims"] >= min_events else "watch",
        })
    return out


def history_for(conn, claimant_key: str) -> list[dict]:
    rows = conn.execute(
        """SELECT o.order_id, o.placed_at, o.subtotal, d.type, d.amount
           FROM orders o JOIN deductions d ON d.order_id = o.id
           WHERE o.claimant_key = ? AND d.contestable = 1
           ORDER BY o.placed_at""",
        (claimant_key,),
    ).fetchall()
    return [dict(r) for r in rows]
