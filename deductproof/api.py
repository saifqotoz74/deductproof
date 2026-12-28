"""HTTP API and the UI."""
from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import claimants, disputes, ingest
from .config import DEDUCTION_TYPES, WEB
from .db import connect, init, uj

app = FastAPI(title="DeductProof", version="0.1.0", docs_url="/api/docs")


def db():
    conn = connect()
    init(conn)
    return conn


@app.get("/api/overview")
def overview():
    conn = db()
    totals = conn.execute(
        """SELECT COUNT(*) orders, ROUND(SUM(subtotal),2) sales, ROUND(SUM(error_charge + refund + adjustment),2) contested,
                  ROUND(SUM(ABS(variance)),2) variance
           FROM orders"""
    ).fetchone()
    by_type = [dict(r) for r in conn.execute(
        """SELECT type, COUNT(*) n, ROUND(SUM(ABS(amount)),2) value FROM deductions
           WHERE contestable = 1 GROUP BY type ORDER BY value DESC""")]
    disputes_summary = conn.execute(
        """SELECT COUNT(*) n,
                  SUM(CASE WHEN status IN ('draft','filed') THEN 1 ELSE 0 END) open,
                  ROUND(SUM(CASE WHEN status='won' THEN recovered_amount ELSE 0 END),2) recovered,
                  SUM(CASE WHEN status='won' THEN 1 ELSE 0 END) won,
                  SUM(CASE WHEN status='lost' THEN 1 ELSE 0 END) lost
           FROM disputes"""
    ).fetchone()
    repeat = claimants.clusters(conn)
    recent = [dict(r) for r in conn.execute(
        """SELECT d.id, d.type, d.amount, d.severity, d.contestable, o.order_id, o.placed_at, o.customer,
                  s.name AS store, s.platform,
                  (SELECT id FROM disputes x WHERE x.deduction_id = d.id) AS dispute_id
           FROM deductions d JOIN orders o ON o.id=d.order_id JOIN stores s ON s.id=d.store_id
           ORDER BY o.placed_at DESC LIMIT 12""")]
    stores = [dict(r) for r in conn.execute("SELECT * FROM stores ORDER BY name")]
    return {
        "totals": dict(totals),
        "by_type": by_type,
        "disputes": dict(disputes_summary),
        "repeat_claimants": repeat[:5],
        "recent": recent,
        "stores": stores,
        "types": DEDUCTION_TYPES,
    }


@app.get("/api/deductions")
def list_deductions(kind: str | None = None, store: int | None = None, contestable: int | None = None, limit: int = 200):
    conn = db()
    sql = """SELECT d.*, o.order_id, o.placed_at, o.customer, o.address, o.subtotal, o.net_payout,
                    o.expected_payout, o.variance, s.name AS store, s.platform,
                    (SELECT id FROM disputes x WHERE x.deduction_id = d.id) AS dispute_id,
                    (SELECT status FROM disputes x WHERE x.deduction_id = d.id) AS dispute_status
             FROM deductions d JOIN orders o ON o.id=d.order_id JOIN stores s ON s.id=d.store_id WHERE 1=1"""
    params: list = []
    if kind:
        sql += " AND d.type = ?"
        params.append(kind)
    if store:
        sql += " AND d.store_id = ?"
        params.append(store)
    if contestable is not None:
        sql += " AND d.contestable = ?"
        params.append(contestable)
    sql += " ORDER BY o.placed_at DESC LIMIT ?"
    params.append(limit)
    return {"deductions": [dict(r) for r in conn.execute(sql, params)]}


@app.get("/api/claimants")
def list_claimants():
    conn = db()
    return {"claimants": claimants.clusters(conn)}


@app.get("/api/claimants/{key}")
def claimant_detail(key: str):
    conn = db()
    return {"key": key, "history": claimants.history_for(conn, key)}


@app.get("/api/disputes")
def list_disputes(status: str | None = None):
    conn = db()
    sql = """SELECT x.*, d.type, d.amount, d.severity, o.customer, o.placed_at, s.name AS store, s.platform
             FROM disputes x JOIN deductions d ON d.id=x.deduction_id JOIN orders o ON o.id=d.order_id
             JOIN stores s ON s.id=d.store_id"""
    params: list = []
    if status and status != "all":
        sql += " WHERE x.status = ?"
        params.append(status)
    sql += " ORDER BY x.created_at DESC"
    rows = [dict(r) for r in conn.execute(sql, params)]
    for r in rows:
        r.pop("packet", None)
    return {"disputes": rows}


@app.get("/api/disputes/{dispute_id}")
def get_dispute(dispute_id: int):
    conn = db()
    row = conn.execute(
        """SELECT x.*, d.type, d.amount, d.severity, o.customer, o.address, o.placed_at, o.order_id AS platform_order,
                  s.name AS store, s.platform
           FROM disputes x JOIN deductions d ON d.id=x.deduction_id JOIN orders o ON o.id=d.order_id
           JOIN stores s ON s.id=d.store_id WHERE x.id=?""", (dispute_id,)).fetchone()
    if not row:
        raise HTTPException(404, "dispute not found")
    out = dict(row)
    out["evidence"] = uj(out["evidence"], [])
    return out


@app.post("/api/deductions/{deduction_id}/dispute")
def open_dispute(deduction_id: int):
    conn = db()
    try:
        return disputes.create_dispute(conn, deduction_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/disputes/{dispute_id}/decide")
def decide(dispute_id: int, payload: dict = Body(...)):
    conn = db()
    try:
        return disputes.decide(
            conn, dispute_id,
            payload.get("status", "filed"),
            payload.get("recovered", 0),
            payload.get("note", ""),
            payload.get("actor", "analyst"),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/disputes/{dispute_id}/packet", response_class=PlainTextResponse)
def packet(dispute_id: int):
    conn = db()
    row = conn.execute("SELECT packet FROM disputes WHERE id=?", (dispute_id,)).fetchone()
    if not row:
        raise HTTPException(404, "dispute not found")
    return row["packet"]


@app.post("/api/import")
async def upload(store_id: int, file: UploadFile):
    conn = db()
    text = (await file.read()).decode("utf-8", "ignore")
    try:
        return ingest.import_csv(conn, store_id, text, actor="upload")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/seed")
def seed():
    conn = db()
    return ingest.seed_demo(conn)


@app.get("/api/events")
def events(limit: int = 100):
    conn = db()
    return {"events": [dict(r) for r in conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))]}


@app.get("/")
def index():
    return FileResponse(Path(WEB) / "index.html")


app.mount("/static", StaticFiles(directory=str(WEB)), name="static")
