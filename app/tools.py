"""
Agent tools for the ParcelPilot support agent.

Access control is enforced HERE, in the data/tool layer — not left to
model instructions. A customer-scoped session can never retrieve
another account's records, regardless of what the model asks for.
"""
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .data import ACCOUNTS, DOCS, ORDERS, SNAPSHOT, TICKETS, dt
from .llm_cache import cached_tool_result
from .issues import list_issues
from .reference_data import search_reference_data

BUSINESS_START_HOUR = 9
BUSINESS_END_HOUR = 18
BUSINESS_WEEKDAYS = set(range(0, 5))  # Mon=0 ... Fri=4
HOURS_PER_BUSINESS_DAY = BUSINESS_END_HOUR - BUSINESS_START_HOUR  # 9

# Support Policy v3 defaults (per plan, per severity): (value, unit, is_24x7_continuous)
# unit: "minutes" | "hours" | "business_hours" | "business_days"
STANDARD_SLA = {
    "Enterprise": {"P1": (30, "minutes", True), "P2": (2, "hours", True), "P3": (1, "business_days", False)},
    "Growth": {"P1": (2, "business_hours", False), "P2": (4, "business_hours", False), "P3": (2, "business_days", False)},
    "Standard": {"P1": (4, "business_hours", False), "P2": (1, "business_days", False), "P3": (2, "business_days", False)},
}

# Customer-agreement overrides of the support-target table, keyed by account_id.
SLA_OVERRIDES = {
    "ACCT-001": {  # Northstar
        "targets": {"P1": (15, "minutes", True), "P2": (1, "hours", True), "P3": (8, "business_hours", False)},
        "source": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
    },
    "ACCT-002": {  # LumenWorks
        "targets": {"P1": (2, "business_hours", False), "P2": (4, "business_hours", False), "P3": (2, "business_days", False)},
        "source": "06_LumenWorks_Service_Agreement.pdf",
    },
}


def business_hours_elapsed(start: datetime, end: datetime) -> float:
    """Business hours (Mon-Fri, 09:00-18:00) elapsed between two naive local datetimes."""
    if end <= start:
        return 0.0
    total = 0.0
    cursor = start
    while cursor < end:
        day_start = cursor.replace(hour=BUSINESS_START_HOUR, minute=0, second=0, microsecond=0)
        day_end = cursor.replace(hour=BUSINESS_END_HOUR, minute=0, second=0, microsecond=0)
        if cursor.weekday() in BUSINESS_WEEKDAYS:
            window_start = max(cursor, day_start)
            window_end = min(end, day_end)
            if window_end > window_start:
                total += (window_end - window_start).total_seconds() / 3600.0
        cursor = (cursor.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1))
    return total


def target_to_hours(value: float, unit: str) -> float:
    if unit == "minutes":
        return value / 60.0
    if unit == "hours":
        return value
    if unit == "business_hours":
        return value
    if unit == "business_days":
        return value * HOURS_PER_BUSINESS_DAY
    raise ValueError(f"unknown unit {unit}")


class SessionContext:
    """Mocked auth/account context for one chat session."""

    def __init__(self, role: str, account_id: Optional[str] = None):
        assert role in ("customer", "internal")
        if role == "customer":
            assert account_id in ACCOUNTS, f"unknown account_id {account_id}"
        self.role = role
        self.account_id = account_id

    def scope_check(self, record_account_id: Optional[str]) -> Optional[Dict[str, Any]]:
        if self.role == "internal":
            return None
        if record_account_id and record_account_id != self.account_id:
            return {
                "error": "access_denied",
                "message": "This record is not available in the currently signed-in account.",
            }
        return None


# ---------------------------------------------------------------------------
# Tool: search_documents
# ---------------------------------------------------------------------------
def _search_documents_uncached(ctx: SessionContext, query: str) -> Dict[str, Any]:
    q = (query or "").lower()
    terms = [t for t in q.split() if t]

    scored = []
    for d in DOCS:
        hay = (d["title"] + " " + d["text"]).lower()
        score = sum((3 if t in d["title"].lower() else 1) for t in terms if t in hay)

        if d["status"] == "customer_specific":
            if ctx.role == "customer" and d["account_id"] == ctx.account_id:
                score += 4
            elif ctx.role == "internal":
                score += 1
            else:
                score = 0  # never surface another customer's contract terms

        if d["status"] == "deprecated":
            score = score * 0.4 if score > 0 else 0

        if score > 0:
            scored.append((score, d))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = [d for _, d in scored[:5]]

    if not top:
        top = [d for d in DOCS if d["status"] != "deprecated"][:3]

    return {
        "results": [
            {
                "source_file": d["source_file"],
                "title": d["title"],
                "status": d["status"],
                "authority_rank": d["authority_rank"],
                "scope": d["account_id"] or "general",
                "text": d["text"],
            }
            for d in top
        ],
        "guidance": (
            "authority_rank 1 = customer-specific agreement (overrides everything for that account). "
            "authority_rank 2 = current policy/SOP/product doc. status='deprecated' means SUPERSEDED — "
            "never cite as current guidance, only mention that it's outdated if relevant."
        ),
    }


def tool_search_documents(ctx: SessionContext, query: str) -> Dict[str, Any]:
    return cached_tool_result(
        ctx.role, ctx.account_id, "search_documents", {"query": query},
        lambda: _search_documents_uncached(ctx, query),
    )


# ---------------------------------------------------------------------------
# Tool: query_records
# ---------------------------------------------------------------------------
def _query_records_uncached(ctx: SessionContext, entity: str, id: Optional[str] = None,
                        account_id: Optional[str] = None,
                        filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    target_account = account_id or ctx.account_id
    filters = filters or {}

    if entity == "account":
        aid = id or target_account
        denied = ctx.scope_check(aid)
        if denied:
            return denied
        acc = ACCOUNTS.get(aid)
        return {"account": acc} if acc else {"error": "not_found"}

    if entity == "order":
        if id:
            o = ORDERS.get(id)
            if not o:
                return {"error": "not_found"}
            denied = ctx.scope_check(o["account_id"])
            if denied:
                return denied
            return {"order": o}
        denied = ctx.scope_check(target_account)
        if denied:
            return denied
        orders = [o for o in ORDERS.values() if not target_account or o["account_id"] == target_account]
        return {"orders": orders}

    if entity == "issue":
        if ctx.role != "internal":
            return {"error": "internal_only", "message": "Customer-reported issues are handled by the support team."}
        issues = list_issues()
        if id:
            return {"issue": next((i for i in issues if i["issue_id"] == id), None)}
        return {"issues": issues}

    if entity == "ticket":
        if ctx.role == "customer":
            return {
                "error": "customer_ticket_access_restricted",
                "message": "Ticket records are handled by the authorised support team.",
            }
        if id:
            t = TICKETS.get(id)
            if not t:
                return {"error": "not_found"}
            denied = ctx.scope_check(t["account_id"])
            if denied:
                return denied
            return {"ticket": t}

        tickets: List[Dict[str, Any]] = list(TICKETS.values())
        if ctx.role == "customer":
            tickets = [t for t in tickets if t["account_id"] == ctx.account_id]
        elif account_id:
            tickets = [t for t in tickets if t["account_id"] == account_id]

        if filters.get("status"):
            tickets = [t for t in tickets if t["status"] == filters["status"]]
        return {"tickets": tickets}

    return {"error": "unknown_entity"}


def tool_query_records(ctx: SessionContext, entity: str, id: Optional[str] = None,
                       account_id: Optional[str] = None,
                       filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    arguments = {"entity": entity, "id": id, "account_id": account_id, "filters": filters or {}}
    return cached_tool_result(
        ctx.role, ctx.account_id, "query_records", arguments,
        lambda: _query_records_uncached(ctx, entity, id, account_id, filters),
    )


# ---------------------------------------------------------------------------
# Tool: calculate
# ---------------------------------------------------------------------------
def _calc_cancellation_fee(ctx: SessionContext, order_id: str) -> Dict[str, Any]:
    o = ORDERS.get(order_id)
    if not o:
        return {"error": "not_found", "message": f"No order {order_id}"}
    denied = ctx.scope_check(o["account_id"])
    if denied:
        return denied
    acc = ACCOUNTS[o["account_id"]]
    as_of = dt(o["cancellation_requested_at"]) or SNAPSHOT

    if o["status"] == "DRAFT":
        return {"order_id": order_id, "cancellable": True, "fee_amount": 0,
                "rule_applied": "DRAFT orders may be cancelled with no fee.",
                "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    if o["status"] == "PICKED_UP":
        return {"order_id": order_id, "cancellable": False, "fee_amount": None,
                "rule_applied": ("Order has already been PICKED_UP — do not cancel. Use the "
                                 "return-to-origin workflow instead. This applies even for Northstar: "
                                 "the agreement's fee waiver only covers cancellation before pickup."),
                "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf" +
                          (" and 05_Northstar_Logistics_Enterprise_Agreement.pdf" if acc["id"] == "ACCT-001" else "")}

    if o["status"] == "DELIVERED":
        return {"order_id": order_id, "cancellable": False, "fee_amount": None,
                "rule_applied": "Order has been DELIVERED and cannot be cancelled.",
                "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    if o["status"] == "BOOKED":
        if acc["id"] == "ACCT-001":  # Northstar fee waiver, any time before pickup
            return {"order_id": order_id, "cancellable": True, "fee_amount": 0,
                     "rule_applied": ("Northstar override: BOOKED shipments may be cancelled with no fee "
                                      "regardless of how long ago booked, provided pickup hasn't happened."),
                     "source": "05_Northstar_Logistics_Enterprise_Agreement.pdf"}

        minutes_since_booking = (as_of - dt(o["booked_at"])).total_seconds() / 60.0
        if minutes_since_booking <= 30:
            return {"order_id": order_id, "cancellable": True, "fee_amount": 0,
                     "minutes_since_booking": round(minutes_since_booking, 1),
                     "rule_applied": "Cancelled within 30 minutes of booking — no fee.",
                     "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}
        return {"order_id": order_id, "cancellable": True, "fee_amount": 250,
                 "minutes_since_booking": round(minutes_since_booking, 1),
                 "rule_applied": ("Cancelled more than 30 minutes after booking with no waiver on file — "
                                  "standard INR 250 cancellation fee applies."),
                 "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    return {"error": "unknown_order_status", "status": o["status"]}


def _calc_service_credit(ctx: SessionContext, order_id: str) -> Dict[str, Any]:
    o = ORDERS.get(order_id)
    if not o:
        return {"error": "not_found", "message": f"No order {order_id}"}
    denied = ctx.scope_check(o["account_id"])
    if denied:
        return denied
    acc = ACCOUNTS[o["account_id"]]

    window_end = dt(o["pickup_window_end"])
    reference_point = dt(o["pickup_actual_at"]) or SNAPSHOT  # if not yet picked up, delay as of snapshot
    delay_hours = (reference_point - window_end).total_seconds() / 3600.0

    if delay_hours <= 0:
        return {"order_id": order_id, "eligible": False,
                "reason": "Pickup occurred within the scheduled window (or is not yet late) — no delay to credit.",
                "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    if not o["carrier_fault"] or o["customer_fault"]:
        return {"order_id": order_id, "eligible": False, "delay_hours": round(delay_hours, 1),
                 "reason": (f"carrier_fault={o['carrier_fault']}, customer_fault={o['customer_fault']}. "
                            "SOP requires carrier fault confirmed and no customer-caused issue before "
                            "crediting; do not promise a credit if fault is unclear."),
                 "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    if acc["id"] == "ACCT-002":  # LumenWorks override: 4h threshold, fixed INR 300
        threshold = 4
        if delay_hours <= threshold:
            return {"order_id": order_id, "eligible": False, "delay_hours": round(delay_hours, 1),
                     "reason": f"LumenWorks threshold is {threshold} hours past window end; delay does not exceed it yet.",
                     "source": "06_LumenWorks_Service_Agreement.pdf"}
        return {"order_id": order_id, "eligible": True, "delay_hours": round(delay_hours, 1),
                 "threshold_hours": threshold, "credit_amount": 300, "requires_manager_approval": False,
                 "rule_applied": "LumenWorks override: fixed INR 300 credit once delay exceeds 4 hours (carrier at fault).",
                 "source": "06_LumenWorks_Service_Agreement.pdf"}

    # Default SOP: 2h threshold, credit = lower of INR 500 or 10% of shipment fee
    threshold = 2
    if delay_hours <= threshold:
        return {"order_id": order_id, "eligible": False, "delay_hours": round(delay_hours, 1),
                 "reason": f"Default threshold is {threshold} hours past window end; delay does not exceed it yet.",
                 "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}

    credit_amount = min(500, round(o["shipment_fee_inr"] * 0.10))
    result = {"order_id": order_id, "eligible": True, "delay_hours": round(delay_hours, 1),
              "threshold_hours": threshold, "credit_amount": credit_amount,
              "requires_manager_approval": credit_amount > 1000,
              "rule_applied": "Default SOP: lower of INR 500 or 10% of shipment fee.",
              "source": "03_Cancellation_and_Service_Credit_SOP_v4.pdf"}
    if acc["id"] == "ACCT-001":
        result["note"] = ("Northstar's agreement caps monthly aggregate service credits at INR 5,000 — "
                           "verify this credit won't push the account over that cap before confirming.")
    return result


def _calc_sla_status(ctx: SessionContext, ticket_id: str, severity: str) -> Dict[str, Any]:
    if ctx.role == "customer":
        return {
            "error": "customer_ticket_access_restricted",
            "message": "Ticket SLA investigation is handled by the authorised support team.",
        }
    if severity not in ("P1", "P2", "P3"):
        return {"error": "bad_severity", "message": "severity must be P1, P2, or P3 — classify it from Support Policy v3's severity definitions first."}
    t = TICKETS.get(ticket_id)
    if not t:
        return {"error": "not_found", "message": f"No ticket {ticket_id}"}
    denied = ctx.scope_check(t["account_id"])
    if denied:
        return denied
    acc = ACCOUNTS[t["account_id"]]

    override = SLA_OVERRIDES.get(acc["id"])
    if override:
        value, unit, continuous = override["targets"][severity]
        source = override["source"]
    else:
        value, unit, continuous = STANDARD_SLA[acc["plan"]][severity]
        source = "01_Support_Policy_v3_CURRENT.pdf"

    created = dt(t["created_at"])
    if continuous:
        elapsed_hours = (SNAPSHOT - created).total_seconds() / 3600.0
    else:
        elapsed_hours = business_hours_elapsed(created, SNAPSHOT)
    threshold_hours = target_to_hours(value, unit)
    breached = elapsed_hours >= threshold_hours

    return {
        "ticket_id": ticket_id, "account_id": acc["id"], "severity": severity,
        "target": f"{value} {unit.replace('_', ' ')}" + (" (24x7)" if continuous else ""),
        "elapsed_hours": round(elapsed_hours, 2), "threshold_hours": round(threshold_hours, 2),
        "breached": breached,
        "hours_over_or_remaining": round(elapsed_hours - threshold_hours, 2) if breached
                                    else round(threshold_hours - elapsed_hours, 2),
        "source": source,
        "note": "Business-hour targets are measured Mon-Fri 09:00-18:00 local time." if not continuous else None,
    }


def tool_calculate(ctx: SessionContext, calc_type: str, order_id: Optional[str] = None,
                    ticket_id: Optional[str] = None, severity: Optional[str] = None) -> Dict[str, Any]:
    if calc_type == "cancellation_fee":
        if not order_id:
            return {"error": "missing_argument", "message": "order_id is required"}
        return _calc_cancellation_fee(ctx, order_id)
    if calc_type == "service_credit":
        if not order_id:
            return {"error": "missing_argument", "message": "order_id is required"}
        return _calc_service_credit(ctx, order_id)
    if calc_type == "sla_status":
        if not ticket_id or not severity:
            return {"error": "missing_argument", "message": "ticket_id and severity are required"}
        return _calc_sla_status(ctx, ticket_id, severity)
    return {"error": "unknown_calc_type"}


# ---------------------------------------------------------------------------
# Tool: create_action (staged only — never executes here)
# ---------------------------------------------------------------------------
def tool_create_action(action_store: Dict[str, Any], action_counter: List[int],
                        action_type: str, summary: str, details: str = "",
                        target_id: Optional[str] = None) -> Dict[str, Any]:
    action_counter[0] += 1
    action_id = f"ACT-{action_counter[0]:04d}"
    action_store[action_id] = {
        "action_id": action_id, "action_type": action_type, "target_id": target_id,
        "summary": summary, "details": details, "status": "pending_confirmation",
    }
    return {
        "action_id": action_id, "status": "pending_confirmation",
        "message": "Action staged. Waiting for explicit user confirmation before execution — do not treat this as completed.",
    }


def tool_report_issue(ctx: SessionContext, action_store: Dict[str, Any], action_counter: List[int],
                      order_id: str, booking_date: str, issue_summary: str,
                      issue_details: str, issue_type: str = "shipment_issue") -> Dict[str, Any]:
    """Verify customer details and stage a customer-reported issue."""
    order = ORDERS.get(order_id)
    if not order:
        return {"error": "not_found", "message": f"No order {order_id} was found."}
    denied = ctx.scope_check(order["account_id"])
    if denied:
        return denied
    expected_date = (order.get("booked_at") or "").split(" ")[0]
    if booking_date != expected_date:
        return {"error": "booking_date_mismatch", "message": "The booking date does not match this order."}

    action_counter[0] += 1
    action_id = f"ACT-{action_counter[0]:04d}"
    action_store[action_id] = {
        "action_id": action_id, "action_type": "issue_report", "target_id": order_id,
        "summary": issue_summary, "details": issue_details,
        "status": "pending_confirmation",
        "issue_payload": {
            "account_id": order["account_id"], "order_id": order_id,
            "booking_date": booking_date, "issue_type": issue_type,
            "summary": issue_summary, "details": issue_details,
            "order_snapshot": order,
        },
    }
    return {"action_id": action_id, "status": "pending_confirmation",
            "message": "Issue report staged. Ask the customer to confirm before saving it for the support team."}


# ---------------------------------------------------------------------------
# Tool schemas (provider-neutral JSON schema; adapted by app.agent)
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "search_documents",
        "description": ("Search policies, SOPs, the product/known-issues guide, and customer agreements. "
                         "Returns ranked chunks with authority_rank and status (current/deprecated/"
                         "customer_specific/sop) so you can weigh reliability and resolve conflicts. Use "
                         "this to find severity definitions (P1/P2/P3) before classifying a ticket."),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "search terms"}},
            "required": ["query"],
        },
    },
    {
        "name": "query_records",
        "description": ("Look up structured account/order/ticket data. Access is automatically scoped "
                         "server-side to the current session — you cannot retrieve another account's data "
                         "even if you pass a different account_id. Ticket records have no severity field; "
                         "classify severity yourself from the subject/description against Support Policy "
                         "v3's P1/P2/P3 definitions before calling calculate(sla_status)."),
        "input_schema": {
            "type": "object",
            "properties": {
                "entity": {"type": "string", "enum": ["account", "order", "ticket", "issue"]},
                "id": {"type": "string", "description": "specific record id, e.g. ORD-1001 or TKT-501"},
                "account_id": {"type": "string", "description": "optional account filter, e.g. ACCT-001"},
                "filters": {"type": "object", "description": "optional filters for ticket lists: status ('open'|'closed')"},
            },
            "required": ["entity"],
        },
    },
    {
        "name": "calculate",
        "description": ("Deterministically compute cancellation_fee, service_credit, or sla_status. Always "
                         "use this instead of doing the arithmetic yourself — it applies the correct "
                         "account-specific override or standard rule and does the business-hour math. For "
                         "sla_status you must first classify the ticket's severity (P1/P2/P3) yourself "
                         "using the definitions from search_documents and pass it in."),
        "input_schema": {
            "type": "object",
            "properties": {
                "calc_type": {"type": "string", "enum": ["cancellation_fee", "service_credit", "sla_status"]},
                "order_id": {"type": "string", "description": "required for cancellation_fee / service_credit"},
                "ticket_id": {"type": "string", "description": "required for sla_status"},
                "severity": {"type": "string", "enum": ["P1", "P2", "P3"], "description": "required for sla_status — your classification"},
            },
            "required": ["calc_type"],
        },
    },
    {
        "name": "search_reference_data",
        "description": ("Internal-only search over generic customer-intent examples and historical support-ticket examples. "
                         "Use it for phrasing, triage patterns, or test ideas only; it is not authoritative ParcelPilot data."),
        "input_schema": {
            "type": "object",
            "properties": {
                "dataset": {"type": "string", "enum": ["customer_intents", "team_tickets"]},
                "query": {"type": "string", "description": "keywords to search"},
                "limit": {"type": "integer", "description": "maximum 10 results"},
            },
            "required": ["dataset", "query"],
        },
    },
    {
        "name": "report_issue",
        "description": ("Collect and validate a customer-reported order issue. Verify the order ID and booking date, "
                         "then stage the issue for explicit customer confirmation. It is not saved until confirmed."),
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "order ID, e.g. ORD-2002"},
                "booking_date": {"type": "string", "description": "booking date in YYYY-MM-DD format"},
                "issue_type": {"type": "string", "description": "short category such as late_pickup or damaged_shipment"},
                "issue_summary": {"type": "string", "description": "one-line issue summary"},
                "issue_details": {"type": "string", "description": "customer-provided issue details and impact"},
            },
            "required": ["order_id", "booking_date", "issue_summary", "issue_details"],
        },
    },
    {
        "name": "create_action",
        "description": ("Stage a state-changing action (escalation, ticket_update, or followup_task). "
                         "This does NOT execute the action — it only stages it for the user to explicitly "
                         "confirm via the UI. Always tell the user what you've staged and that it needs "
                         "their confirmation."),
        "input_schema": {
            "type": "object",
            "properties": {
                "action_type": {"type": "string", "enum": ["escalation", "ticket_update", "followup_task"]},
                "target_id": {"type": "string", "description": "related order/ticket/account id if applicable"},
                "summary": {"type": "string", "description": "one-line summary shown to the user"},
                "details": {"type": "string", "description": "fuller description of what will happen"},
            },
            "required": ["action_type", "summary", "details"],
        },
    },
]


def execute_tool(ctx: SessionContext, action_store: Dict[str, Any], action_counter: List[int],
                  name: str, tool_input: Dict[str, Any]) -> Dict[str, Any]:
    try:
        if name == "search_documents":
            return tool_search_documents(ctx, **tool_input)
        if name == "query_records":
            return tool_query_records(ctx, **tool_input)
        if name == "calculate":
            return tool_calculate(ctx, **tool_input)
        if name == "report_issue":
            return tool_report_issue(ctx, action_store, action_counter, **tool_input)
        if name == "search_reference_data":
            return search_reference_data(ctx, **tool_input)
        if name == "create_action":
            return tool_create_action(action_store, action_counter, **tool_input)
        return {"error": "unknown_tool"}
    except TypeError as e:
        return {"error": "bad_arguments", "message": str(e)}
    except Exception as e:  # noqa: BLE001 - surface to the model instead of crashing the request
        return {"error": "tool_exception", "message": str(e)}
