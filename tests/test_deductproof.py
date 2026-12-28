import os, tempfile
os.environ.setdefault("DEDUCTPROOF_DB", os.path.join(tempfile.mkdtemp(prefix="dp-test-"), "test.db"))

import pytest
from fastapi.testclient import TestClient

from deductproof import ingest
from deductproof.api import app
from deductproof.claimants import clusters
from deductproof.db import connect, init
from deductproof.disputes import build_packet

client = TestClient(app)

SAMPLE = """Order ID,Date,Customer,Delivery Address,Subtotal,Commission,Marketing,Other Fees,Error Charges,Adjustments,Refund,Net Payout
A-1,2026-12-01 18:20,Dana Ruiz,10 Oak St,50.00,12.50,2.00,1.00,0,0,0,34.50
A-2,2026-12-02 19:10,Dana Ruiz,10 Oak St,60.00,15.00,0,1.00,55.00,0,0,-11.00
A-3,2026-12-03 20:00,Sam Lee,4 Pine St,40.00,10.00,0,1.00,0,0,0,25.00
"""


@pytest.fixture(scope="module")
def conn():
    c = connect()
    init(c)
    store_id = ingest.ensure_store(c, "Test Kitchen", "DoorDash")
    ingest.import_csv(c, store_id, SAMPLE, actor="test")
    yield c
    c.close()


def test_headers_from_a_platform_export_are_mapped(conn):
    mapping = ingest.map_headers(["Order ID", "Net Payout", "Error Charges", "Delivery Address"])
    assert mapping["order_id"] == "Order ID"
    assert mapping["net_payout"] == "Net Payout"
    assert mapping["error_charge"] == "Error Charges"


def test_order_arithmetic_and_variance(conn):
    row = conn.execute("SELECT * FROM orders WHERE order_id='A-2'").fetchone()
    assert row["expected_payout"] == pytest.approx(-11.00)
    assert row["variance"] == pytest.approx(0.0)
    short = conn.execute("SELECT * FROM orders WHERE order_id='A-3'").fetchone()
    assert short["variance"] == pytest.approx(-4.00)  # reported 25 vs expected 29


def test_contestable_deductions_are_created(conn):
    rows = conn.execute("SELECT type, amount FROM deductions WHERE contestable=1").fetchall()
    kinds = {r["type"] for r in rows}
    assert "error_charge" in kinds
    assert "variance" in kinds


def test_repeat_claimant_cluster_is_detected(conn):
    store_id = conn.execute("SELECT id FROM stores LIMIT 1").fetchone()["id"]
    more = """Order ID,Date,Customer,Delivery Address,Subtotal,Commission,Marketing,Other Fees,Error Charges,Adjustments,Refund,Net Payout
A-4,2026-12-04 18:00,Dana Ruiz,10 Oak St,45.00,11.00,0,1.00,40.00,0,0,-7.00
A-5,2026-12-05 18:00,Dana Ruiz,10 Oak St,55.00,13.00,0,1.00,48.00,0,0,-7.00
"""
    ingest.import_csv(conn, store_id, more, actor="test")
    found = [c for c in clusters(conn) if c["customer"] == "Dana Ruiz"]
    assert found and found[0]["claims"] >= 3
    assert "10 Oak St" in found[0]["address"]


def test_packet_contains_arithmetic_and_evidence(conn):
    ded = conn.execute("SELECT id FROM deductions WHERE type='error_charge' LIMIT 1").fetchone()
    packet = build_packet(conn, ded["id"])
    assert "Expected payout" in packet["packet"]
    assert "Evidence to attach" in packet["packet"]
    assert packet["deadline"]


def test_dispute_lifecycle(conn):
    ded = conn.execute("SELECT id FROM deductions WHERE type='error_charge' LIMIT 1").fetchone()
    created = client.post(f"/api/deductions/{ded['id']}/dispute").json()
    assert created["id"]
    won = client.post(f"/api/disputes/{created['id']}/decide", json={"status": "won", "recovered": 12.5}).json()
    assert won["status"] == "won"
    detail = client.get(f"/api/disputes/{created['id']}").json()
    assert detail["recovered_amount"] == 12.5


def test_overview_and_seed_endpoints():
    seed = client.post("/api/seed").json()
    assert seed["stores"]
    overview = client.get("/api/overview").json()
    assert overview["totals"]["orders"] > 0
    assert overview["totals"]["contested"] > 0
