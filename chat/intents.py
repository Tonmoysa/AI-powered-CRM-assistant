from __future__ import annotations

import re
from typing import Final

ORDER_TRACKING: Final = "order_tracking"
CANCELLATION: Final = "cancellation"
REFUND: Final = "refund"
PRODUCT_INQUIRY: Final = "product_inquiry"
COMPLAINT: Final = "complaint"
GENERAL: Final = "general"

SUPPORT_INTENTS: Final[tuple[str, ...]] = (
    ORDER_TRACKING,
    CANCELLATION,
    REFUND,
    PRODUCT_INQUIRY,
    COMPLAINT,
    GENERAL,
)

_COMPLAINT_PHRASES: Final[tuple[str, ...]] = (
    "complaint",
    "complain",
    "not happy",
    "unhappy",
    "frustrated",
    "furious",
    "angry",
    "terrible",
    "horrible",
    "unacceptable",
    "worst experience",
    "speak to a manager",
    "talk to a manager",
    "this is ridiculous",
    "dispute",
    "scam",
    "fraud",
    "sue",
    "lawyer",
    "অভিযোগ",
    "রাগ",
    "খারাপ সেবা",
)

_REFUND_PHRASES: Final[tuple[str, ...]] = (
    "refund",
    "money back",
    "reimburse",
    "reimbursement",
    "chargeback",
    "get my money",
    "reverse payment",
    "ফেরত",
    "টাকা ফেরত",
)

_CANCELLATION_PHRASES: Final[tuple[str, ...]] = (
    "cancel",
    "cancellation",
    "void order",
    "stop my order",
    "stop the order",
    "don't want the order",
    "do not want the order",
    "বাতিল",
    "অর্ডার বাতিল",
)

_ORDER_TRACKING_PHRASES: Final[tuple[str, ...]] = (
    "where is my order",
    "where's my order",
    "wismo",
    "track my order",
    "track order",
    "tracking number",
    "tracking id",
    "delivery date",
    "when will i get",
    "when will it arrive",
    "has it shipped",
    "order status",
    "still not delivered",
    "অর্ডার কোথায়",
    "ডেলিভারি",
)

_PRODUCT_PHRASES: Final[tuple[str, ...]] = (
    "how much is",
    "what is the price",
    "price of",
    "specs",
    "specification",
    "warranty",
    "is it compatible",
    "dimensions",
    "weight of",
    "color options",
    "size chart",
    "battery life",
    "waterproof",
    "sku",
    "model number",
    "tell me about the",
    "do you sell",
    "do you have",
    "do you carry",
    "do you stock",
    "got any",
    "can i buy",
    "is there a",
    "looking for a",
    "in stock",
    "out of stock",
    "product details",
    "iphone",
    "ipad",
    "samsung",
    "প্রোডাক্ট",
    "দাম কত",
    "আছে কি",
)


def _normalize(text: str) -> str:
    return (text or "").strip().lower()


def _has_phrase(haystack: str, phrases: tuple[str, ...]) -> bool:
    return any(p in haystack for p in phrases)


def _order_id_mentioned(text: str) -> bool:
    return bool(re.search(r"\b\d{4,}\b", text))


def _classify_from_text(text: str, allow_complaint: bool) -> str | None:
    if allow_complaint and _has_phrase(text, _COMPLAINT_PHRASES):
        return COMPLAINT
    if _has_phrase(text, _REFUND_PHRASES):
        return REFUND
    if _has_phrase(text, _CANCELLATION_PHRASES):
        return CANCELLATION
    if _has_phrase(text, _ORDER_TRACKING_PHRASES):
        return ORDER_TRACKING
    if _order_id_mentioned(text):
        return ORDER_TRACKING
    if _has_phrase(text, _PRODUCT_PHRASES):
        return PRODUCT_INQUIRY
    return None


def classify_support_intent(
    message: str,
    history: list[dict[str, str]],
) -> str:
    """
    Best-effort intent for analytics/routing. Uses the latest user message first;
    for short follow-ups, incorporates recent conversation text.
    """
    primary = _normalize(message)
    if not primary:
        return GENERAL

    direct = _classify_from_text(primary, allow_complaint=True)
    if direct is not None:
        return direct

    words = primary.split()
    if len(words) > 6:
        return GENERAL

    # Only prior *user* lines: assistant replies often mention "refund"/"order" and
    # would falsely skew intent for short follow-ups (e.g. "do you have iPhone?").
    context_parts: list[str] = []
    for m in history[-8:]:
        if m.get("role") == "user" and m.get("content"):
            context_parts.append(_normalize(m["content"]))
    combined = f"{primary} {' '.join(context_parts)}"

    inherited = _classify_from_text(
        combined,
        allow_complaint=_has_phrase(primary, _COMPLAINT_PHRASES),
    )
    return inherited if inherited is not None else GENERAL
