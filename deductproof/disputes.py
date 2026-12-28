"""Dispute packets: the evidence and the words to send, per deduction."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .claimants import history_for
from .config import DEDUCTION_TYPES
from .db import j, now, uj

EVIDENCE_CHECKLIST = [
    "Order receipt with items and modifiers as the kitchen received it",
    "Packaging photo taken at handoff (timestamp visible)",
    "Driver pickup photo or signature from the tablet",
    "Delivery timestamp versus the platform's promised time",
    "Item-level weight or count from the kitchen scale, if used",
    "Prior disputes for the same customer or address",
]


def _deadline(placed_at: str, window_days: int) -> str:
    try:
        base = datetime.fromisoformat(placed_at)
    except (TypeError, ValueError):
        base = datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return (base + timedelta(days=window_days)).date().isoformat()


def build_packet(conn, deduction_id: int) -> dict:
    row = conn.execute(
        """SELECT d.*, o.order_id, o.placed_at, o.customer, o.address, o.claimant_key,
                  o.subtotal, o.commission, o.marketing, o.fees, o.error_charge, o.adjustment,
                  o.refund, o.net_payout, o.expected_payout, o.variance,
                  s.name AS store_name, s.platform, s.window_days
           FROM deductions d
           JOIN orders o ON o.id = d.order_id
           JOIN stores s ON s.id = d.store_id
           WHERE d.id = ?""",
        (deduction_id,),
    ).fetchone()
    if not row:
        raise ValueError("deduction not found")
    d = dict(row)
    history = history_for(conn, d["claimant_key"]) if d.get("claimant_key") else []
    repeat = len(history) >= 3
    deadline = _deadline(d["placed_at"], d.get("window_days") or 30)

    amount = abs(d["amount"])
    lines = [
        f"# Dispute packet — {d['store_name']} · {d['platform']} · order {d['order_id']}",
        "",
        f"**Deduction:** {DEDUCTION_TYPES.get(d['type'], d['type'])} · ${amount:,.2f}  ",
        f"**Order date:** {d['placed_at']}  ",
        f"**Contest deadline:** {deadline}  ",
        f"**Customer:** {d['customer'] or 'not provided'} · {d['address'] or 'no address'}",
        "",
        "## What the order should have paid",
        f"- Subtotal ${d['subtotal']:,.2f}",
        f"- Commission −${d['commission']:,.2f}",
        f"- Marketing −${d['marketing']:,.2f}",
        f"- Other fees −${d['fees']:,.2f}",
        f"- Refund −${d['refund']:,.2f}",
        f"- Adjustment −${d['adjustment']:,.2f}",
        f"- Expected payout **${d['expected_payout']:,.2f}**",
        f"- Reported payout **${d['net_payout']:,.2f}**",
        f"- Difference **${d['variance']:,.2f}**",
        "",
        "## Claimant history",
    ]
    if history:
        for h in history[:10]:
            lines.append(f"- {h['placed_at']} · {h['order_id']} · {h['type']} · ${abs(h['amount']):,.2f}")
        if repeat:
            lines.append(
                f"\nThis address has filed {len(history)} contestable claims since {history[0]['placed_at'][:10]}. "
                "The pattern is the argument: repeated claims against one household."
            )
    else:
        lines.append("- No prior contestable claims for this customer.")

    lines += ["", "## Evidence to attach"]
    lines += [f"- [ ] {item}" for item in EVIDENCE_CHECKLIST]

    claim = (
        f"We are contesting the {DEDUCTION_TYPES.get(d['type'], d['type']).lower()} of ${amount:,.2f} "
        f"on order {d['order_id']} ({d['placed_at']}). "
        f"The order was prepared and handed off as recorded; the deduction does not match the order arithmetic"
        + (f" and leaves a ${abs(d['variance']):,.2f} unexplained gap" if abs(d["variance"]) >= 0.05 else "")
        + (f". This customer has {len(history)} prior contestable claims on file" if repeat else "")
        + ". Attached is the evidence listed above. Please review and reverse the charge."
    )
    lines += ["", "## Dispute text", "", claim]
    return {
        "deduction_id": deduction_id,
        "order_id": d["order_id"],
        "store": d["store_name"],
        "platform": d["platform"],
        "type": d["type"],
        "amount": round(amount, 2),
        "deadline": deadline,
        "repeat_claimant": repeat,
        "claimant_claims": len(history),
        "claim": claim,
        "packet": "\n".join(lines),
    }


def create_dispute(conn, deduction_id: int, actor: str = "analyst") -> dict:
    existing = conn.execute("SELECT id FROM disputes WHERE deduction_id=?", (deduction_id,)).fetchone()
    if existing:
        return {"id": existing["id"], "existing": True}
    built = build_packet(conn, deduction_id)
    cur = conn.execute(
        """INSERT INTO disputes (deduction_id, order_id, status, channel, deadline, packet, claim, evidence, created_at, updated_at)
           VALUES (?,?, 'draft', ?, ?, ?, ?, ?, ?, ?)""",
        (
            deduction_id, built["order_id"], built["platform"], built["deadline"], built["packet"],
            built["claim"], j(EVIDENCE_CHECKLIST), now(), now(),
        ),
    )
    conn.execute(
        "INSERT INTO events (ts, actor, action, entity, detail) VALUES (?,?,?,?,?)",
        (now(), actor, "dispute.create", f"deduction:{deduction_id}", j({"amount": built["amount"]})),
    )
    conn.commit()
    return {"id": cur.lastrowid, "existing": False, **built}


def decide(conn, dispute_id: int, status: str, recovered: float = 0.0, note: str = "", actor: str = "analyst") -> dict:
    if status not in {"filed", "won", "lost", "withdrawn"}:
        raise ValueError("status must be filed, won, lost or withdrawn")
    row = conn.execute("SELECT * FROM disputes WHERE id=?", (dispute_id,)).fetchone()
    if not row:
        raise ValueError("dispute not found")
    conn.execute(
        "UPDATE disputes SET status=?, recovered_amount=?, decided_at=?, updated_at=? WHERE id=?",
        (status, round(float(recovered or 0), 2), now() if status in {"won", "lost", "withdrawn"} else None, now(), dispute_id),
    )
    conn.execute(
        "INSERT INTO events (ts, actor, action, entity, detail) VALUES (?,?,?,?,?)",
        (now(), actor, f"dispute.{status}", f"dispute:{dispute_id}", j({"recovered": recovered, "note": note})),
    )
    conn.commit()
    return {"id": dispute_id, "status": status, "recovered": recovered}
