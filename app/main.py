import os
import uuid
import logging
from pathlib import Path
from typing import Dict, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from openai import APIError, AuthenticationError, BadRequestError, RateLimitError

# Load the project-root .env regardless of the directory used to start Uvicorn.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=True)

from .agent import AgentSession, run_turn
from .dashboard import compute_dashboard
from .llm_cache import prime_knowledge_cache
from .issues import create_issue, resolve_issue

prime_knowledge_cache()

app = FastAPI(title="ParcelPilot Support API")
logger = logging.getLogger("parcelpilot")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo only — restrict in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store. A real deployment would back this with a proper
# session/auth layer (and real login instead of a role/account dropdown).
SESSIONS: Dict[str, AgentSession] = {}


class StartSessionRequest(BaseModel):
    role: str  # "customer" | "internal"
    account_id: Optional[str] = None


class ChatRequest(BaseModel):
    session_id: str
    message: str


@app.post("/api/session")
def start_session(req: StartSessionRequest):
    if req.role not in ("customer", "internal"):
        raise HTTPException(400, "role must be 'customer' or 'internal'")
    if req.role == "customer" and not req.account_id:
        raise HTTPException(400, "account_id is required for customer sessions")
    session_id = str(uuid.uuid4())
    SESSIONS[session_id] = AgentSession(role=req.role, account_id=req.account_id)
    return {"session_id": session_id, "role": req.role, "account_id": req.account_id}


@app.post("/api/chat")
def chat(req: ChatRequest):
    session = SESSIONS.get(req.session_id)
    if not session:
        raise HTTPException(404, "unknown session_id — call /api/session first")
    if not os.environ.get("GROQ_API_KEY"):
        raise HTTPException(500, "GROQ_API_KEY is not set on the server")
    try:
        result = run_turn(session, req.message)
    except AuthenticationError as exc:
        logger.error("Groq authentication failed: %s", exc)
        raise HTTPException(502, "Groq rejected GROQ_API_KEY. Check that it is a valid Groq API key.") from exc
    except RateLimitError as exc:
        logger.error("Groq rate/quota limit: %s", exc)
        raise HTTPException(429, "Groq rate or quota limit reached. Check this Groq API key's limits.") from exc
    except BadRequestError as exc:
        logger.error("Groq request rejected: %s", exc)
        raise HTTPException(502, f"Groq rejected the request: {exc}") from exc
    except APIError as exc:
        logger.error("Groq API request failed: %s", exc)
        raise HTTPException(502, f"Groq API request failed: {exc}") from exc
    return result


@app.post("/api/actions/{session_id}/{action_id}/confirm")
def confirm_action(session_id: str, action_id: str):
    session = SESSIONS.get(session_id)
    if not session or action_id not in session.actions:
        raise HTTPException(404, "unknown session or action id")
    action = session.actions[action_id]
    if action["status"] != "pending_confirmation":
        raise HTTPException(409, f"action is '{action['status']}', not pending_confirmation")
    # This is the ONLY code path that actually executes a staged action.
    if action["action_type"] == "issue_report":
        issue = create_issue(action["issue_payload"])
        action["issue_id"] = issue["issue_id"]
    action["status"] = "executed"
    return {"action_id": action_id, "status": "executed", "issue_id": action.get("issue_id")}


@app.post("/api/actions/{session_id}/{action_id}/cancel")
def cancel_action(session_id: str, action_id: str):
    session = SESSIONS.get(session_id)
    if not session or action_id not in session.actions:
        raise HTTPException(404, "unknown session or action id")
    action = session.actions[action_id]
    if action["status"] != "pending_confirmation":
        raise HTTPException(409, f"action is '{action['status']}', not pending_confirmation")
    action["status"] = "cancelled"
    return {"action_id": action_id, "status": "cancelled"}


@app.post("/api/issues/{issue_id}/resolve")
def resolve_customer_issue(issue_id: str, session_id: str, resolution: str = "Resolved by support team"):
    session = SESSIONS.get(session_id)
    if not session:
        raise HTTPException(404, "unknown session_id")
    if session.ctx.role != "internal":
        raise HTTPException(403, "issue resolution is internal-only")
    issue = resolve_issue(issue_id, resolution)
    if not issue:
        raise HTTPException(404, "unknown issue_id")
    return {"issue_id": issue_id, "status": "resolved", "resolved_at": issue["resolved_at"]}


@app.get("/api/dashboard")
def dashboard(session_id: str):
    """Internal-only proactive issue detection view."""
    session = SESSIONS.get(session_id)
    if not session:
        raise HTTPException(404, "unknown session_id")
    if session.ctx.role != "internal":
        raise HTTPException(403, "dashboard is internal-only")
    return compute_dashboard()


# Serve the static frontend (index.html) at "/"
static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.isdir(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
