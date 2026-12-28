"""Settings, platform column aliases and deduction taxonomy."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DEDUCTPROOF_DATA", ROOT / "data"))
DB_PATH = Path(os.environ.get("DEDUCTPROOF_DB", DATA / "deductproof.db"))
WEB = Path(__file__).resolve().parent / "web"

# Days a merchant has to contest a deduction after the payout posts. Platforms
# change this; it is configurable per store rather than hard-coded in logic.
DEFAULT_WINDOW_DAYS = 30

# Column aliases seen in merchant-facing payout exports. A store can also supply
# its own mapping; nothing here is sent anywhere.
COLUMN_ALIASES = {
    "order_id": ["order id", "order_id", "order", "order number", "reference"],
    "placed_at": ["date", "order date", "placed_at", "timestamp", "order time"],
    "customer": ["customer", "customer name", "consumer", "diner"],
    "address": ["address", "delivery address", "dropoff", "delivery_address"],
    "subtotal": ["subtotal", "food sales", "order subtotal", "item total", "sales"],
    "commission": ["commission", "platform fee", "service fee", "commission fee"],
    "marketing": ["marketing", "promotions", "marketing fee", "advertising"],
    "fees": ["fees", "other fees", "processing", "regulatory fee", "small order fee"],
    "error_charge": ["error charge", "error charges", "missing item", "incorrect order", "customer refund"],
    "adjustment": ["adjustment", "adjustments", "credit", "other adjustment"],
    "refund": ["refund", "refunds", "chargeback", "dispute"],
    "net_payout": ["net payout", "payout", "net", "amount paid", "deposit"],
}

DEDUCTION_TYPES = {
    "error_charge": "Customer-reported problem (missing item, wrong order)",
    "refund": "Refund or chargeback passed back to the store",
    "adjustment": "Unclassified adjustment",
    "commission": "Platform commission",
    "marketing": "Promotion or advertising fee",
    "fees": "Processing, regulatory or small-order fees",
    "variance": "Unexplained gap between expected and reported payout",
}

# Which deduction types are worth contesting, and how the packet is framed.
CONTESTABLE = {"error_charge", "refund", "adjustment", "variance"}

SEVERITY_BANDS = [(150, "critical"), (60, "high"), (20, "medium"), (0, "low")]


def severity_for(amount: float) -> str:
    for floor, label in SEVERITY_BANDS:
        if abs(amount) >= floor:
            return label
    return "low"
