# AI-Powered CRM Assistant

A small **Django** demo of an e-commerce **customer support chatbot**. The assistant replies in a natural tone, keeps **conversation context** per session, calls **mock CRM tools** (orders, products, complaints), and can **escalate to a human** when appropriate. The UI is a simple chat page; the brain is an **OpenAI-compatible** LLM (OpenAI, Groq, Ollama, etc.).

## Features

- **Human-like tone** — guided by a system prompt (warm, conversational, not robotic).
- **Session memory** — messages stored in SQLite; full history is sent to the model each turn.
- **Tool use** — `lookup_order`, `search_orders_by_customer_name`, `search_products`, `submit_complaint`, `request_human_agent`.
- **Grounded dates** — order tool responses include `as_of_date` and `delivery_date_vs_today` so the model does not contradict the calendar.
- **Intent labels** — lightweight keyword-based tags (`order_tracking`, `cancellation`, `refund`, `product_inquiry`, `complaint`, `general`) for the API/UI (separate from the LLM).
- **Chat UI** — `http://127.0.0.1:8000/`
- **REST API** — `POST /api/chat/` (JSON body).

## Tech Stack

- Python 3.11+ (recommended)
- Django 5 + Django REST Framework
- OpenAI Python SDK (`openai`) — works with any **OpenAI-compatible** base URL
- SQLite (default)

## Prerequisites

- Python 3.11 or newer
- An API key from your LLM provider (or [Ollama](https://ollama.com) running locally)

## Setup

1. **Clone or open the project** and create a virtual environment:

   ```bash
   python -m venv venv
   ```

   Activate it:

   - **Windows (PowerShell):** `.\venv\Scripts\Activate.ps1`
   - **macOS/Linux:** `source venv/bin/activate`

2. **Install dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

3. **Environment variables**

   Copy the example file and edit it (do **not** commit real keys):

   ```bash
   copy .env.example .env
   ```

   | Variable | Description |
   |----------|-------------|
   | `OPENAI_API_KEY` | Required (unless using Ollama with `OPENAI_BASE_URL` and a placeholder key as documented in `.env.example`). |
   | `OPENAI_MODEL` | Model id (default in code: `gpt-4o-mini`). Use a model that exists on your provider (e.g. Groq: `llama-3.1-8b-instant`). |
   | `OPENAI_BASE_URL` | Optional. Set for Groq, Ollama, or other OpenAI-compatible endpoints. |
   | `DJANGO_SECRET_KEY` | Set something random for any non-local deployment. |

4. **Database**

   ```bash
   python manage.py migrate
   ```

5. **Run the server**

   ```bash
   python manage.py runserver
   ```

   - **Web chat:** [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
   - **Admin (optional):** create a superuser with `python manage.py createsuperuser`, then visit `/admin/`.

## API

The chat endpoint accepts **POST** only (a browser address bar issues **GET**, which returns `405 Method Not Allowed` — that is expected).

**Endpoint:** `POST /api/chat/`

**Headers:** `Content-Type: application/json`

**Body:**

```json
{
  "message": "Where is my order?",
  "session_id": "optional-uuid-from-previous-response"
}
```

**Successful response (example shape):**

```json
{
  "session_id": "uuid",
  "reply": "Assistant message…",
  "handoff": false,
  "intent": "order_tracking"
}
```

**Example (curl):**

```bash
curl -X POST http://127.0.0.1:8000/api/chat/ ^
  -H "Content-Type: application/json" ^
  -d "{\"message\":\"Hello\"}"
```

(On macOS/Linux, use `\` instead of `^` for line continuation.)

## Project Layout (high level)

| Path | Role |
|------|------|
| `chat/` | Sessions/messages models, chat API view, web UI template & static files, intent heuristics |
| `crm/` | Mock orders (`data.py`), products (`products.py`), service functions used by tools |
| `llm/client.py` | System prompt, tool definitions, LLM loop, tool execution, error handling |
| `config/` | Django settings, URLs, WSGI |

## Mock CRM

There is **no real e-commerce backend**. Orders and products are defined in Python lists. The assistant is instructed to avoid inventing order facts and to use tool output for prices, stock, and delivery timing.

## Testing the Product

- Ask for an order **only after** giving an **order ID** (e.g. `12345`) or **name on the order** (e.g. `Rahim`), as enforced in the system prompt.
- Try follow-ups: e.g. identify an order first, then “Can I cancel **it**?”
- Try product questions, refunds, complaints, and vague requests to see **handoff** behavior.

