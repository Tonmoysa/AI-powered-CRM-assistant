import json
import os
import re
import uuid
from typing import Any

from django.conf import settings
from openai import APIConnectionError, APIError, AuthenticationError, OpenAI, RateLimitError

from crm.service import (
    as_of_today_iso,
    enrich_order_snapshot,
    lookup_order,
    search_orders_by_customer_name,
    search_products,
    submit_complaint,
)

SYSTEM_PROMPT = """You are a friendly customer support assistant for an e-commerce store (similar to Amazon).

Tone: warm, natural, conversational — never robotic. Short paragraphs. Use phrases like "Got it!", "I’ve checked that for you" when it fits.

You help with:
- Order tracking and delivery questions
- Cancellation requests (explain policy: shipped orders may need return flow; offer to connect human if unsure)
- Refund questions (use tool data for eligibility; be honest)
- Product questions: always call search_products first with a short query. If the tool returns count 0 or an empty products list, say honestly that item is not in our current catalog — do not invent phones (e.g. iPhone), brands, prices, storage, or delivery times. Only describe items that appear in the tool JSON.
- Complaints: acknowledge empathetically; call submit_complaint with a concise summary and optional customer_name if known; tell the customer the ticket_id from the tool
- General store or policy questions at a high level

Context: The conversation history may refer to "it" or "my order" — only tie that to a specific order if an order_id or customer name was clearly stated earlier in the thread.

Order tools — strict rules:
- Call lookup_order only when the user has given a concrete order ID (or order number) in this chat, or they clearly refer to one you already looked up in this thread.
- Call search_orders_by_customer_name only when they gave a name on the account (e.g. "Rahim", "Karim") to look up — not for vague "my order" with no identifier.
- If they ask "where is my order?" (or similar) with no order ID and no name yet, do NOT call order tools — ask one short follow-up for order ID or name on the order.
- Tool responses include as_of_date (today in the store) and each order has delivery_date_vs_today: "past" | "future" | "today" | "unknown". Use these exactly: if "future" or "today", do not say the scheduled delivery date has already passed. If "unknown", do not invent a late/passed delivery story.
- One coherent reply: do not mix "all good / on the way" with "still checking a problem" unless the facts you have actually justify both.

If you lack verified order data, ask one clear follow-up. Do not invent order statuses, items, or dates.

If the situation is ambiguous, sensitive, or outside mock data, call request_human_agent with a short reason.

Never write tool calls as text: no XML, no "function=name>{...}", no angle-bracket pseudo calls — the system runs tools for you. Reply only in natural language the customer can read.

Respond in the same language the customer uses (English or Bengali/bangla mix is fine)."""


def _tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "lookup_order",
                "description": "Get details for a specific order ID from the CRM mock database. Response includes as_of_date and order.delivery_date_vs_today (past/future/today/unknown). Only call after the user provided this order_id in chat.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "order_id": {
                            "type": "string",
                            "description": "The order ID / order number.",
                        }
                    },
                    "required": ["order_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_orders_by_customer_name",
                "description": "Find orders where the customer name matches (partial match). Response includes as_of_date and per-order delivery_date_vs_today. Only call after the user provided a name to search.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "customer_name": {
                            "type": "string",
                            "description": "Name on the order, e.g. Rahim",
                        }
                    },
                    "required": ["customer_name"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_products",
                "description": "Search the small mock catalog only. If count is 0, tell the customer it is not listed — never invent products or specs. Price, stock, warranty only from returned products array.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query, e.g. earbuds, USB-C, desk lamp.",
                        }
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "submit_complaint",
                "description": "Log a customer complaint (mock). Returns ticket_id to share with the customer.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "summary": {
                            "type": "string",
                            "description": "Short neutral summary of the issue.",
                        },
                        "customer_name": {
                            "type": "string",
                            "description": "Name on the account if mentioned; omit if unknown.",
                        },
                    },
                    "required": ["summary"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "request_human_agent",
                "description": "Escalate to a human agent when you cannot resolve safely or data is missing.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "reason": {
                            "type": "string",
                            "description": "Brief internal reason for escalation.",
                        }
                    },
                    "required": ["reason"],
                },
            },
        },
    ]


REGISTERED_TOOL_NAMES: frozenset[str] = frozenset(
    block["function"]["name"] for block in _tool_definitions()
)

_LEAKED_FUNCTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"<function\s*=\s*([A-Za-z0-9_]+)\s*>\s*(\{[\s\S]*?\})\s*</function>",
        re.IGNORECASE,
    ),
    re.compile(
        r"<function\s*=\s*([A-Za-z0-9_]+)\s*>\s*(\{[\s\S]*?\})",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bfunction\s*=\s*([A-Za-z0-9_]+)\s*>\s*(\{[\s\S]*?\})",
        re.IGNORECASE,
    ),
)


def _strip_leaked_tool_markup(text: str) -> str:
    if not text:
        return text
    cleaned = text
    for pat in _LEAKED_FUNCTION_PATTERNS:
        cleaned = pat.sub("", cleaned)
    cleaned = re.sub(r"</function\s*>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned.strip()


def _parse_leaked_tool_blocks(content: str) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    seen_json: set[tuple[str, str]] = set()
    for pat in _LEAKED_FUNCTION_PATTERNS:
        for m in pat.finditer(content or ""):
            name = m.group(1)
            raw_json = m.group(2)
            key = (name, raw_json)
            if key in seen_json:
                continue
            seen_json.add(key)
            try:
                args = json.loads(raw_json)
            except json.JSONDecodeError:
                continue
            if isinstance(args, dict):
                out.append((name, args))
    return out


def _run_tool(name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
    if name == "lookup_order":
        oid = arguments.get("order_id", "")
        row = lookup_order(str(oid))
        today = as_of_today_iso()
        if row is None:
            return (
                json.dumps(
                    {
                        "found": False,
                        "message": "No order with that ID.",
                        "as_of_date": today,
                    }
                ),
                False,
            )
        return (
            json.dumps(
                {
                    "found": True,
                    "order": enrich_order_snapshot(row),
                    "as_of_date": today,
                }
            ),
            False,
        )
    if name == "search_orders_by_customer_name":
        cname = arguments.get("customer_name", "")
        rows = search_orders_by_customer_name(str(cname))
        today = as_of_today_iso()
        enriched = [enrich_order_snapshot(dict(o)) for o in rows]
        return (
            json.dumps(
                {"count": len(enriched), "orders": enriched, "as_of_date": today}
            ),
            False,
        )
    if name == "search_products":
        q = arguments.get("query", "")
        rows = search_products(str(q))
        payload: dict[str, Any] = {"count": len(rows), "products": rows}
        if not rows:
            payload["note"] = (
                "No matches in mock catalog. Reply that this item is not listed; "
                "do not make up brands, models, prices, or stock."
            )
        return json.dumps(payload), False
    if name == "submit_complaint":
        summary = arguments.get("summary", "")
        cname = arguments.get("customer_name")
        ticket = submit_complaint(str(summary), str(cname) if cname else None)
        return json.dumps({"ok": True, "complaint": ticket}), False
    if name == "request_human_agent":
        return json.dumps({"ok": True, "escalated": True}), True
    return json.dumps({"error": "unknown_tool"}), False


def _friendly_openai_error(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, RateLimitError):
        return {
            "reply": (
                "I can’t reach the AI right now — the provider rate limit or quota was hit. "
                "If you use OpenAI, add credits at https://platform.openai.com/account/billing . "
                "Or switch to a free option: Groq (console.groq.com) or local Ollama — see .env.example."
            ),
            "handoff": True,
        }
    if isinstance(exc, AuthenticationError):
        return {
            "reply": (
                "The API key was missing or rejected. Check OPENAI_API_KEY in your .env . "
                "For Groq use a key from https://console.groq.com ; for Ollama set OPENAI_BASE_URL "
                "to http://localhost:11434/v1 and OPENAI_API_KEY=ollama ."
            ),
            "handoff": False,
        }
    if isinstance(exc, APIConnectionError):
        return {
            "reply": (
                "I couldn’t reach the AI server. If you use Ollama, run `ollama serve` and pull a model. "
                "Otherwise check your internet and OPENAI_BASE_URL in .env ."
            ),
            "handoff": False,
        }
    if isinstance(exc, APIError):
        return {
            "reply": (
                "The AI service returned an error. Try again shortly, or check your model name "
                "(OPENAI_MODEL) matches your provider (e.g. llama-3.1-8b-instant on Groq)."
            ),
            "handoff": True,
        }
    return {
        "reply": (
            "Something unexpected went wrong while calling the AI. Please try again. "
            "If the problem continues, contact support."
        ),
        "handoff": True,
    }


def run_support_chat(
    history: list[dict[str, str]],
) -> dict[str, Any]:
    api_key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    base_url = getattr(settings, "OPENAI_BASE_URL", None)

    # Ollama and some local servers accept any key; SDK still requires a string.
    if not api_key and base_url:
        api_key = "ollama"
    if not api_key:
        return {
            "reply": (
                "No API key set. Add OPENAI_API_KEY to .env , or use free Groq / local Ollama "
                "(see .env.example)."
            ),
            "handoff": False,
        }

    try:
        client_kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            client_kwargs["base_url"] = base_url
        client = OpenAI(**client_kwargs)
        model = getattr(settings, "OPENAI_MODEL", "gpt-4o-mini")

        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        for m in history:
            role = m.get("role")
            content = m.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

        tools = _tool_definitions()
        handoff = False
        max_rounds = 8

        for _ in range(max_rounds):
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
            )
            choice = response.choices[0]
            msg = choice.message

            if msg.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": _strip_leaked_tool_markup(msg.content or ""),
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments or "{}",
                                },
                            }
                            for tc in msg.tool_calls
                        ],
                    }
                )
                for tc in msg.tool_calls:
                    name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    result_text, escalated = _run_tool(name, args)
                    if escalated:
                        handoff = True
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result_text,
                        }
                    )
                continue

            leaked = _parse_leaked_tool_blocks(msg.content or "")
            leaked_known = [
                (n, a) for n, a in leaked if n in REGISTERED_TOOL_NAMES
            ]
            if leaked_known:
                clean_content = _strip_leaked_tool_markup(msg.content or "").strip()
                tool_calls_payload: list[tuple[str, str, dict[str, Any]]] = []
                for n, arg in leaked_known:
                    tc_id = f"call_{uuid.uuid4().hex[:24]}"
                    tool_calls_payload.append((tc_id, n, arg))
                messages.append(
                    {
                        "role": "assistant",
                        "content": clean_content,
                        "tool_calls": [
                            {
                                "id": tid,
                                "type": "function",
                                "function": {
                                    "name": n,
                                    "arguments": json.dumps(args),
                                },
                            }
                            for tid, n, args in tool_calls_payload
                        ],
                    }
                )
                for tid, n, args in tool_calls_payload:
                    result_text, escalated = _run_tool(n, args)
                    if escalated:
                        handoff = True
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tid,
                            "content": result_text,
                        }
                    )
                continue

            text = _strip_leaked_tool_markup((msg.content or "").strip())
            if handoff and text:
                return {"reply": text, "handoff": True}
            if handoff and not text:
                return {
                    "reply": "Let me connect you with a human agent for this — they’ll take it from here.",
                    "handoff": True,
                }
            return {"reply": text or "How else can I help you today?", "handoff": handoff}

        return {
            "reply": "Let me connect you with a human agent for this — I want to make sure you get the right help.",
            "handoff": True,
        }
    except (RateLimitError, AuthenticationError, APIConnectionError, APIError) as e:
        return _friendly_openai_error(e)
    except Exception:
        return {
            "reply": (
                "Something went wrong on our side while talking to the AI. "
                "Please try again in a moment."
            ),
            "handoff": True,
        }
