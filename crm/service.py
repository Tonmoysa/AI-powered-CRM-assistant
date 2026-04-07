import uuid
from datetime import date
from typing import Any

from django.utils import timezone

from .data import MOCK_ORDERS
from .products import MOCK_PRODUCTS


def as_of_today_iso() -> str:
    return timezone.localdate().isoformat()


def delivery_vs_today(delivery_date: str | None) -> str:
    if not delivery_date:
        return "unknown"
    try:
        d = date.fromisoformat(str(delivery_date)[:10])
    except ValueError:
        return "unknown"
    today = timezone.localdate()
    if d < today:
        return "past"
    if d > today:
        return "future"
    return "today"


def enrich_order_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["delivery_date_vs_today"] = delivery_vs_today(row.get("delivery_date"))
    return out


def lookup_order(order_id: str) -> dict[str, Any] | None:
    oid = str(order_id).strip()
    for o in MOCK_ORDERS:
        if str(o["order_id"]) == oid:
            return dict(o)
    return None


def search_orders_by_customer_name(name: str) -> list[dict[str, Any]]:
    q = (name or "").strip().lower()
    if not q:
        return []
    return [dict(o) for o in MOCK_ORDERS if q in o["user"].lower()]


def search_products(query: str) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    if not q:
        return []
    tokens = [w for w in q.split() if len(w) > 2]
    out: list[dict[str, Any]] = []
    for p in MOCK_PRODUCTS:
        blob = f"{p['sku']} {p['name']} {p.get('summary', '')}".lower()
        if q in blob or any(t in blob for t in tokens):
            out.append(dict(p))
    return out


def submit_complaint(summary: str, customer_name: str | None = None) -> dict[str, Any]:
    ticket = f"CMP-{uuid.uuid4().hex[:8].upper()}"
    return {
        "ticket_id": ticket,
        "status": "received",
        "summary_preview": (summary or "")[:200],
        "customer_name": (customer_name or "").strip() or None,
    }
