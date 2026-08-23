# ParcelPilot Support — Python Backend

A FastAPI backend for the ParcelPilot AI support agent, with the same tool
set, access-control logic, and confirmation flow as the browser-only
version, plus a minimal static frontend served from the same app.

## Structure
```
app/
  data.py       mock document/account/order/ticket data (candidate data pack stand-in)
  tools.py      tool implementations + access control, enforced server-side
  agent.py      system prompt + agentic tool-calling loop against the Groq API
  dashboard.py  proactive issue detection (recurring issues, SLA risk)
  llm_cache.py   file-backed knowledge and account-scoped tool-result cache
  main.py       FastAPI routes + session store + static file serving
static/
  index.html    chat UI + internal ops dashboard, talks to the API above
scripts/
  cli_chat.py   terminal chat client, useful for testing without a browser
```

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Or put GROQ_API_KEY=... in the project-root .env file.
export GROQ_API_KEY=...
```

## Run
```bash
uvicorn app.main:app --reload
```
Open http://localhost:8000 for the chat UI, or in another terminal:
```bash
python scripts/cli_chat.py --role customer --account ACCT-001   # Northstar Logistics
python scripts/cli_chat.py --role internal
```

Accounts in the data pack: `ACCT-001` Northstar Logistics (Enterprise, custom agreement),
`ACCT-002` LumenWorks (Growth, custom agreement), `ACCT-003` Beacon Retail (Standard, no
agreement), `ACCT-004` Axis Labs (Enterprise, no agreement). All amounts are INR.

## API
- `POST /api/session {role, account_id?}` → `{session_id}` — mocked login/context.
- `POST /api/chat {session_id, message}` → `{transcript, pending_actions}` — one agent turn; `transcript` is an ordered list of assistant text and tool calls (with inputs/outputs) so a UI can show tool routing.
- `POST /api/actions/{session_id}/{action_id}/confirm` — the **only** code path that executes a staged `create_action`.
- `POST /api/actions/{session_id}/{action_id}/cancel` — discards a staged action.
- `GET /api/dashboard?session_id=...` — internal-only proactive issue detection (403 for customer sessions).

## Data pack
`app/data.py` is transcribed directly from the real candidate data pack (`data_pack/` in the
repo root: the six PDFs and `ParcelPilot_Assessment_Data.xlsx`) — nothing in it is synthetic.
If the pack changes, regenerate `app/data.py` from the new files; nothing else in the
agent/tool layer is hardcoded to specific IDs.

## Local knowledge cache and demo data
On startup, the backend saves the current accounts, orders, tickets, and document chunks
to `.cache/knowledge_cache.json`. Document searches and structured-record lookups are
cached with the session role and account in the cache key, so customer data cannot be
reused across accounts. Delete that file to rebuild the cache after changing the data.

The complete requested sources are also stored in `.cache/groq_knowledge_cache.json`:
the ParcelPilot assessment workbook, the team ticket CSV, and the Bitext customer-intent
CSV. This is local application memory; Groq does not retain this cache automatically.

`ACCT-TEST` is a synthetic Growth account for local testing. It includes
`ORD-TEST-001`, `ORD-TEST-002`, `TKT-TEST-001`, and `TKT-TEST-002`; these records are
marked `is_dummy: true` and are not part of the supplied assessment data.

Customer-reported issues are verified against the signed-in account and order booking
date, staged for explicit confirmation, and then saved to `.cache/issues.json`. The
team assistant can review them with `query_records(entity="issue")`.

Optional reference datasets are available only to the team assistant through
`search_reference_data`: `customer_intents` searches the Bitext examples for intent and
phrasing ideas, while `team_tickets` searches the generic ticket CSV for testing and
triage patterns. Neither dataset overrides the ParcelPilot workbook or policy pack.

## Notes
- Sessions are in-memory and reset on server restart — fine for a demo, not for production.
- Access control (`SessionContext.scope_check` in `tools.py`) runs on every structured-data and calculation call regardless of what the model requests, so a customer session cannot retrieve another account's data even via a crafted prompt.
- Ticket severity (P1/P2/P3) has no field in the source data — the chat agent classifies it from Support Policy v3's definitions before calling `calculate(sla_status, ...)`; the dashboard uses a documented keyword heuristic instead (see `app/dashboard.py` docstring and the product note for why).
