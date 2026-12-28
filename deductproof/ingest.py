"""Import payout exports and reconcile what should have landed."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime, timedelta, timezone

from .config import COLUMN_ALIASES, CONTESTABLE, severity_for
from .db import init, j, now


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").strip().lower())


def map_headers(fieldnames: list[str]) -> dict[str, str]:
    """Map a platform's export columns onto our schema."""
    lookup = {_norm(f): f for f in fieldnames or []}
    mapping: dict[str, str] = {}
    for target, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            key = _norm(alias)
            if key in lookup:
                mapping[target] = lookup[key]
                break
    return mapping


def _money(value) -> float:
    if value in (None, ""):
        return 0.0
    text = str(value).replace("$", "").replace(",", "").strip()
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return round(float(text), 2)
    except ValueError:
        return 0.0


def claimant_key(name: str, address: str) -> str:
    basis = f"{(name or '').strip().lower()}|{(address or '').strip().lower()}"
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]


def import_csv(conn, store_id: int, text: str, actor: str = "import") -> dict:
    reader = csv.DictReader(io.StringIO(text))
    mapping = map_headers(reader.fieldnames or [])
    if "order_id" not in mapping or "net_payout" not in mapping:
        raise ValueError(
            "could not find an order id and a payout column; pass --map or rename the columns"
        )
    inserted, skipped = 0, 0
    for row in reader:
        get = lambda field: row.get(mapping[field], "") if field in mapping else ""
        order_id = str(get("order_id")).strip()
        if not order_id:
            skipped += 1
            continue
        subtotal = _money(get("subtotal"))
        commission = abs(_money(get("commission")))
        marketing = abs(_money(get("marketing")))
        fees = abs(_money(get("fees")))
        error_charge = abs(_money(get("error_charge")))
        adjustment = abs(_money(get("adjustment")))
        refund = abs(_money(get("refund")))
        net = _money(get("net_payout"))
        expected = round(subtotal - commission - marketing - fees - error_charge - adjustment - refund, 2)
        variance = round(net - expected, 2)
        customer = (get("customer") or "").strip()
        address = (get("address") or "").strip()
        cur = conn.execute(
            """INSERT OR IGNORE INTO orders (store_id, order_id, placed_at, customer, address, claimant_key,
               subtotal, commission, marketing, fees, error_charge, adjustment, refund, net_payout,
               expected_payout, variance, raw, imported_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                store_id, order_id, (get("placed_at") or "").strip(), customer, address,
                claimant_key(customer, address), subtotal, commission, marketing, fees, error_charge,
                adjustment, refund, net, expected, variance, j(row), now(),
            ),
        )
        if cur.rowcount:
            inserted += 1
            _write_deductions(conn, cur.lastrowid, store_id, error_charge, adjustment, refund, variance)
        else:
            skipped += 1
    conn.commit()
    return {"inserted": inserted, "skipped": skipped, "mapped": sorted(mapping)}


def _write_deductions(conn, order_row_id: int, store_id: int, error_charge, adjustment, refund, variance):
    entries = []
    if error_charge:
        entries.append(("error_charge", -abs(error_charge), "Reported by customer or driver"))
    if refund:
        entries.append(("refund", -abs(refund), "Refund or chargeback passed to the store"))
    if adjustment:
        entries.append(("adjustment", -abs(adjustment), "Unclassified platform adjustment"))
    if abs(variance) >= 0.05:
        entries.append(("variance", variance, "Reported payout differs from the order arithmetic"))
    for kind, amount, reason in entries:
        conn.execute(
            """INSERT INTO deductions (order_id, store_id, type, amount, reason, severity, contestable, created_at)
               VALUES (?,?,?,?,?,?,?,?)""",
            (order_row_id, store_id, kind, amount, reason, severity_for(amount),
             1 if kind in CONTESTABLE else 0, now()),
        )


def ensure_store(conn, name: str, platform: str, window_days: int = 30) -> int:
    row = conn.execute("SELECT id FROM stores WHERE name=?", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO stores (name, platform, window_days, created_at) VALUES (?,?,?,?)",
        (name, platform, window_days, now()),
    )
    conn.commit()
    return cur.lastrowid


def demo_rows(seed: int = 7) -> list[dict]:
    """Synthetic payout rows shaped like a real merchant export.

    Deliberately includes: platform commission, marketing fees, error charges,
    a repeat claimant ring, a few refunds, and orders where the reported payout
    does not match the arithmetic (the variance case).
    """
    import random

    rng = random.Random(seed)
    rows = []
    start = datetime.now(timezone.utc) - timedelta(days=70)
    customers = [
        ("Marisol Alvarez", "1180 Fell St, Apt 4"),
        ("Devon Pike", "455 Bryant St"),
        ("Priya Raman", "77 Alameda Ave"),
        ("Tom Okafor", "2100 Mission St"),
        ("Sasha Lindqvist", "9 Judah St"),
        ("Ben Ortiz", "330 Clement St"),
        ("Hana Ito", "612 Divisadero St"),
        ("Luis Ferrer", "88 Potrero Ave"),
    ]
    order_no = 1000
    for day in range(70):
        date = start + timedelta(days=day)
        for _ in range(rng.randint(3, 9)):
            order_no += 1
            name, address = rng.choice(customers)
            subtotal = round(rng.uniform(18, 96), 2)
            commission = round(subtotal * rng.uniform(0.15, 0.30), 2)
            marketing = round(subtotal * rng.uniform(0, 0.08), 2) if rng.random() < 0.5 else 0.0
            fees = round(rng.uniform(0.3, 2.4), 2)
            error_charge = round(rng.uniform(9, 48), 2) if rng.random() < 0.07 else 0.0
            adjustment = round(rng.uniform(2, 12), 2) if rng.random() < 0.03 else 0.0
            refund = round(subtotal * rng.uniform(0.4, 1.0), 2) if rng.random() < 0.02 else 0.0
            expected = round(subtotal - commission - marketing - fees - error_charge - adjustment - refund, 2)
            net = expected
            if rng.random() < 0.04:
                net = round(expected - rng.uniform(3, 25), 2)  # unexplained shortfall
            rows.append({
                "order_id": f"DD-{order_no}",
                "placed_at": date.strftime("%Y-%m-%d %H:%M"),
                "customer": name,
                "address": address,
                "subtotal": subtotal,
                "commission": commission,
                "marketing": marketing,
                "fees": fees,
                "error_charge": error_charge,
                "adjustment": adjustment,
                "refund": refund,
                "net_payout": net,
            })
    # A repeat claimant: same diner, same address, claiming a missing item weekly.
    for week in range(9):
        order_no += 1
        date = start + timedelta(days=week * 7 + 2)
        subtotal = round(rng.uniform(42, 88), 2)
        commission = round(subtotal * 0.25, 2)
        fees = 1.5
        error_charge = round(subtotal * 0.9, 2)
        rows.append({
            "order_id": f"DD-{order_no}",
            "placed_at": date.strftime("%Y-%m-%d %H:%M"),
            "customer": "Marisol Alvarez",
            "address": "1180 Fell St, Apt 4",
            "subtotal": subtotal,
            "commission": commission,
            "marketing": 0.0,
            "fees": fees,
            "error_charge": error_charge,
            "adjustment": 0.0,
            "refund": 0.0,
            "net_payout": round(subtotal - commission - fees - error_charge, 2),
        })
    return rows


def rows_to_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def seed_demo(conn, actor: str = "seed") -> dict:
    init(conn)
    stores = [
        ("Fell Street Kitchen", "DoorDash", 30),
        ("Fell Street Kitchen", "Uber Eats", 30),
        ("Mission Taqueria", "DoorDash", 30),
    ]
    stats = []
    for i, (name, platform, window) in enumerate(stores):
        store_id = ensure_store(conn, name, platform, window)
        rows = demo_rows(seed=7 + i * 13)
        result = import_csv(conn, store_id, rows_to_csv(rows), actor)
        stats.append({"store": name, "platform": platform, **result})
    conn.execute(
        "INSERT INTO events (ts, actor, action, entity, detail) VALUES (?,?,?,?,?)",
        (now(), actor, "seed.demo", "stores", j(stats)),
    )
    conn.commit()
    return {"stores": stats}
