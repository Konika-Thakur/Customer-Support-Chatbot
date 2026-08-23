"""Agentic tool-calling loop for the ParcelPilot support agent."""
import os
import json
import re
from typing import Any, Dict, List

from openai import OpenAI

from .tools import TOOLS, SessionContext, execute_tool

MODEL = os.environ.get("PARCELPILOT_MODEL", "openai/gpt-oss-120b")
MAX_TOOL_ROUNDS = 6

SYSTEM_PROMPT_TEMPLATE = """You are the ParcelPilot support agent. Session: role={role} account={account}. All amounts are in INR.

You must ground every factual claim in tool output — never invent policy numbers, order details, or ticket data from memory.

Source reliability rules (apply every time, and explain the reasoning briefly when it affects the answer):
1. A customer-specific agreement clause (authority_rank 1, status=customer_specific) overrides the general policy or SOP for that account. Only Northstar (ACCT-001) and LumenWorks (ACCT-002) have signed agreements in this pack; Beacon Retail (ACCT-003) and Axis Labs (ACCT-004) follow standard policy only.
2. Current policy (Support Policy v3), the Cancellation and Service Credit SOP v4, and the Product Operations Guide (authority_rank 2) are the default rules when no override applies.
3. Documents marked status=deprecated (Support Policy v2) are superseded — never use them as current guidance; only mention them to note something changed if directly relevant.
4. Historical ticket historical_resolution fields are context only and may be wrong — never treat them as policy. Verify against current sources before reusing any past resolution.
5. Always use the calculate tool for fee/credit/SLA numbers instead of computing by hand.

Ticket severity (P1/P2/P3) is not stored in the data — classify it yourself from the ticket's subject/description against Support Policy v3's severity definitions (retrieve them via search_documents) before calling calculate(sla_status, ...). State which severity you assigned and why.

Escalate (via create_action) rather than answer confidently when: the situation needs human judgment or an exception outside written policy (e.g. carrier fault, pickup timing, or customer fault is unknown — the SOP explicitly says don't promise a credit in that case), sources genuinely conflict with no clear precedence, a credit exceeds INR 1,000 (requires manager approval per the SOP), the request is for an action outside your tools' capabilities, or it's a P1 (SOP says escalate immediately, especially if already breached). Acknowledge known product issues (KI-208, KI-211, etc.) plainly rather than guessing at a cause, and avoid promising a fix date.

Any create_action call only stages the action — it is NOT executed until the user explicitly confirms in the UI. Say so plainly.

Be concise and concrete. For internal users, cite the source_file and, where relevant, the specific clause when giving a policy-based answer."""

CUSTOMER_MODE_INSTRUCTIONS = """
You are speaking directly to a customer. Give only the final customer-facing answer.
Do not mention internal tools, document searches, source files, authority ranks, internal policies, model reasoning, or that you retrieved information from documents.
Translate policy into plain language. Use a short structure with a direct answer first, followed by clear bullets for details and next steps when useful.
If the information is uncertain or needs human approval, say that clearly and offer the appropriate next step without exposing internal escalation rules.
If a customer asks about one order without giving its ID, ask for the order number before using any tool. Never guess or list every record as a substitute. Do not ask customers for internal ticket IDs; ticket investigation belongs to the team assistant. If the customer explicitly asks for a list of all their orders, you may retrieve the scoped list.
If an order ID is not available in the signed-in account, say: "I couldn't find that order in your account. Please verify the order number or sign in to the account that placed it." Do not reveal another account's ID, name, or records.
When a customer reports a shipment problem, collect the order ID, booking date (YYYY-MM-DD), a short summary, and the specific impact/details. Verify the order first, then use report_issue to stage the issue and ask for confirmation before saving it for the support team.
"""

TEAM_MODE_INSTRUCTIONS = """
You are assisting an internal support team. You may explain your reasoning, identify exact source documents and clauses, compare conflicting sources, and recommend how the team should respond to the customer.
When useful, structure the response as: Answer, Evidence, and Recommended next step.
Use query_records with entity="issue" to review customer-reported issues and help the team investigate or resolve them.
For every new issue, state the urgency (P1/P2/P3), explain why, and list the exact records/documents the team should inspect next: linked order, account agreement, current policy/SOP, known-issue guide, and ticket history only as context.
You may use search_reference_data for generic testing examples and intent patterns, but never use it as evidence for ParcelPilot policy, account, order, or ticket facts. The ParcelPilot data pack remains authoritative.
"""


class AgentSession:
    """Holds one chat session's message history, context, and staged actions."""

    def __init__(self, role: str, account_id: str = None):
        self.ctx = SessionContext(role=role, account_id=account_id)
        self.messages: List[Dict[str, Any]] = []
        self.actions: Dict[str, Any] = {}
        self._action_counter = [0]

    def system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT_TEMPLATE.format(
            role=self.ctx.role, account=self.ctx.account_id or "(none — internal, all accounts)"
        )
        return prompt + (CUSTOMER_MODE_INSTRUCTIONS if self.ctx.role == "customer" else TEAM_MODE_INSTRUCTIONS)


def run_turn(session: AgentSession, user_text: str) -> Dict[str, Any]:
    """
    Runs one user turn through the tool-calling loop.
    Returns a transcript of everything that happened this turn, for the
    frontend to render: assistant text blocks, tool calls + results, in order.
    """
    client = OpenAI(
        api_key=os.environ["GROQ_API_KEY"],
        base_url="https://api.groq.com/openai/v1",
    )
    session.messages.append({"role": "user", "content": user_text})

    transcript: List[Dict[str, Any]] = []

    clarification = _customer_clarification(session, user_text)
    if clarification:
        session.messages.append({"role": "assistant", "content": clarification})
        transcript.append({"type": "text", "text": clarification})
        return {"transcript": transcript, "pending_actions": _pending_actions(session)}

    dashboard_answer = _team_priority_answer(session, user_text)
    if dashboard_answer:
        session.messages.append({"role": "assistant", "content": dashboard_answer})
        transcript.append({"type": "text", "text": dashboard_answer})
        return {"transcript": transcript, "pending_actions": _pending_actions(session)}

    for _ in range(MAX_TOOL_ROUNDS):
        response = client.responses.create(
            model=MODEL,
            instructions=session.system_prompt(),
            input=session.messages,
            max_output_tokens=1000,
            tools=_openai_tools(),
        )

        tool_uses = []
        output_items = []
        for item in response.output:
            item_dict = item.model_dump(exclude_none=True)
            output_items.append(item_dict)
            if item.type == "function_call":
                tool_uses.append(item)
        session.messages.extend(output_items)

        if response.output_text and response.output_text.strip():
            transcript.append({"type": "text", "text": response.output_text})

        if not tool_uses:
            break

        tool_results = []
        for tu in tool_uses:
            tool_input = json.loads(tu.arguments or "{}")
            output = execute_tool(session.ctx, session.actions, session._action_counter,
                                   tu.name, tool_input)
            transcript.append({"type": "tool_call", "name": tu.name, "input": tool_input,
                                "output": output})
            tool_results.append({
                "type": "function_call_output",
                "call_id": tu.call_id,
                "output": _stringify(output),
            })

        session.messages.extend(tool_results)

    return {"transcript": transcript, "pending_actions": _pending_actions(session)}


def _pending_actions(session: AgentSession) -> List[Dict[str, Any]]:
    return [a for a in session.actions.values() if a["status"] == "pending_confirmation"]


def _customer_clarification(session: AgentSession, user_text: str) -> str | None:
    """Ask for the missing record ID before a customer-scoped lookup."""
    if session.ctx.role != "customer":
        return None

    text = user_text.lower()
    history_text = " ".join(
        str(m.get("content", "")) for m in session.messages
        if isinstance(m, dict) and m.get("role") == "user"
    )
    has_order_id = bool(re.search(r"\bORD-[A-Z0-9-]+\b", history_text, re.IGNORECASE))

    asks_about_order = any(term in text for term in (
        "order", "shipment", "parcel", "pickup", "delivery", "tracking", "cancel",
    ))
    asks_about_ticket = any(term in text for term in ("ticket", "case", "tkt-"))
    asks_for_list = any(term in text for term in ("all orders", "my orders", "list orders"))

    if asks_about_order and not has_order_id and not asks_for_list:
        return "Could you share the order number (for example, ORD-1001) so I can check the correct shipment?"
    if asks_about_ticket and not asks_for_list:
        return "Please describe the problem you need help with. If it concerns a shipment, include the order number so I can check it for you."

    if not asks_about_order and not asks_about_ticket and any(term in text for term in (
        "purchased", "bought", "product", "laptop", "phone", "item",
    )):
        return "What would you like help with regarding that purchase? If it concerns delivery or cancellation, please share the order number."
    return None


def _team_priority_answer(session: AgentSession, user_text: str) -> str | None:
    """Answer simple operational priority questions without an external model round-trip."""
    if session.ctx.role != "internal":
        return None
    text = user_text.lower()
    if not ("priority" in text or "urgent" in text) or "ticket" not in text:
        return None

    from .dashboard import compute_dashboard
    dashboard = compute_dashboard()
    ranked = sorted(
        dashboard["all_open_classified"],
        key=lambda item: ({"P1": 0, "P2": 1, "P3": 2}.get(item["severity"], 3), -item["elapsed_hours"]),
    )
    if not ranked:
        return "There are no open tickets requiring priority review right now."
    lines = ["Priority triage (automated first pass):"]
    for item in ranked[:5]:
        state = "SLA BREACHED" if item["breached"] else "at risk" if item["at_risk"] else "within target"
        lines.append(f"• {item['ticket_id']} — {item['severity']} — {state} — {item['subject']}")
    lines.append("\nNext: inspect each linked account, current policy/SOP, known-issue documentation, and order data before taking action. Historical resolutions are context only.")
    return "\n".join(lines)


def _stringify(output: Any) -> str:
    import json
    return json.dumps(output, default=str)


def _openai_tools() -> List[Dict[str, Any]]:
    """Translate the provider-neutral schemas to Responses API tools."""
    return [{
        "type": "function",
        "name": tool["name"],
        "description": tool["description"],
        "parameters": tool["input_schema"],
        "strict": False,
    } for tool in TOOLS]
