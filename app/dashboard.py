"""
Proactive issue detection over the real ticket/order data (Problem 1).

This view is fully automated (no LLM call), so ticket severity — which
has no field in the source data — is assigned by a documented keyword
heuristic below rather than the careful reasoning the chat agent applies
against Support Policy v3's P1/P2/P3 definitions. That trade-off is
intentional and called out in the product note: this dashboard is a
triage aid, not the system of record for a policy-backed answer.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .data import ACCOUNTS, SNAPSHOT, TICKETS, dt
from .tools import STANDARD_SLA, SLA_OVERRIDES, business_hours_elapsed, target_to_hours
from .issues import list_issues

P1_KEYWORDS = ["all shipment creation", "http 500", "every user", "cannot create any shipment",
               "api key", "credential", "security incident", "exposure", "production outage", "outage"]
P2_KEYWORDS = ["bulk upload fails", "fails for", "degraded", "unavailable", "workaround", "fails"]

KI_MATCHERS = {
    "KI-208": {
        "title": "Bulk Upload failures on large CSVs (Investigating)",
        "keywords": ["bulk upload", "csv"],
    },
    "KI-211": {
        "title": "SwiftShip pickup webhook delay (Monitoring)",
        "keywords": ["swiftship", "booked"],
    },
}

# Curated explanations for historical resolutions known to conflict with
# current sources in this dataset. Any other closed ticket with a
# historical_resolution still gets a generic "review" flag.
RESOLUTION_CONFLICTS = {
    "TKT-450": ("Agent charged a INR 250 cancellation fee, but Northstar's Enterprise Agreement "
                "(active for all of 2026) waives BOOKED cancellation fees entirely, regardless of "
                "timing. This resolution predates or ignores that override and is incorrect."),
    "TKT-451": ('Agent told the customer "Growth plan only supports 3,000 rows," but the Product '
                "Operations Guide states the documented plan limit is 5,000 rows — 3,000 is the "
                "threshold above which KI-208's bug causes intermittent failures, not a plan cap. "
                "This resolution conflates a known bug with a product limit and is misleading."),
}


def classify_severity_heuristic(subject: str, description: str) -> str:
    text = f"{subject} {description}".lower()
    if any(k in text for k in P1_KEYWORDS):
        return "P1"
    if any(k in text for k in P2_KEYWORDS):
        return "P2"
    return "P3"


def _sla_for_ticket(t: Dict[str, Any], severity: str) -> Dict[str, Any]:
    acc = ACCOUNTS[t["account_id"]]
    override = SLA_OVERRIDES.get(acc["id"])
    if override:
        value, unit, continuous = override["targets"][severity]
        source = override["source"]
    else:
        value, unit, continuous = STANDARD_SLA[acc["plan"]][severity]
        source = "01_Support_Policy_v3_CURRENT.pdf"
    created = dt(t["created_at"])
    elapsed = (SNAPSHOT - created).total_seconds() / 3600.0 if continuous else business_hours_elapsed(created, SNAPSHOT)
    threshold = target_to_hours(value, unit)
    return {"elapsed_hours": elapsed, "threshold_hours": threshold, "source": source,
            "target_label": f"{value} {unit.replace('_', ' ')}" + (" (24x7)" if continuous else "")}


def compute_dashboard() -> Dict[str, Any]:
    open_tickets = [t for t in TICKETS.values() if t["status"] == "open"]

    classified = []
    for t in open_tickets:
        severity = classify_severity_heuristic(t["subject"], t["description"])
        sla = _sla_for_ticket(t, severity)
        breached = sla["elapsed_hours"] >= sla["threshold_hours"]
        at_risk = (not breached) and (sla["threshold_hours"] - sla["elapsed_hours"] <= 1.0)
        classified.append({
            "ticket_id": t["id"], "account_id": t["account_id"], "account_name": ACCOUNTS[t["account_id"]]["name"],
            "subject": t["subject"], "severity": severity, "target": sla["target_label"],
            "elapsed_hours": round(sla["elapsed_hours"], 2), "threshold_hours": round(sla["threshold_hours"], 2),
            "breached": breached, "at_risk": at_risk, "source": sla["source"],
        })

    breached_list = [c for c in classified if c["breached"]]
    at_risk_list = [c for c in classified if c["at_risk"]]

    known_issue_matches = []
    for ki_id, meta in KI_MATCHERS.items():
        matches = []
        for t in TICKETS.values():  # include closed, for blast-radius visibility
            text = f"{t['subject']} {t['description']}".lower()
            if any(k in text for k in meta["keywords"]):
                matches.append({"ticket_id": t["id"], "account_id": t["account_id"], "status": t["status"]})
        if matches:
            accounts = sorted({m["account_id"] for m in matches})
            known_issue_matches.append({
                "known_issue_id": ki_id, "title": meta["title"],
                "tickets": matches, "accounts_affected": accounts, "cross_account": len(accounts) > 1,
            })

    resolution_flags = []
    for t in TICKETS.values():
        if t["status"] == "closed" and t.get("historical_resolution"):
            explanation = RESOLUTION_CONFLICTS.get(
                t["id"], "Historical resolution not yet reconciled against current sources — verify before reuse.")
            resolution_flags.append({
                "ticket_id": t["id"], "account_id": t["account_id"],
                "historical_resolution": t["historical_resolution"], "flag": explanation,
                "verified_conflict": t["id"] in RESOLUTION_CONFLICTS,
            })

    reported_issues = list_issues()
    local_tz = timezone(timedelta(hours=5, minutes=30))
    local_today = datetime.now(local_tz).date()

    def is_today(value: str) -> bool:
        if not value:
            return False
        try:
            return datetime.fromisoformat(value).astimezone(local_tz).date() == local_today
        except ValueError:
            return False

    reported_today = [i for i in reported_issues if is_today(i.get("created_at", ""))]
    resolved_today = [i for i in reported_issues if is_today(i.get("resolved_at", ""))]
    issue_cards = [{
        "issue_id": i["issue_id"], "ticket_id": i.get("ticket_id"), "status": i.get("status"),
        "priority": i.get("priority", "P3"), "order_id": i.get("order_id"),
        "account_id": i.get("account_id"), "summary": i.get("summary"),
        "details": i.get("details"), "recommended_next_step": i.get("recommended_next_step"),
    } for i in sorted(reported_issues, key=lambda x: x.get("created_at", ""), reverse=True)]

    return {
        "snapshot": SNAPSHOT.isoformat(),
        "stats": {
            "open_tickets": len(open_tickets),
            "p1_open": len([c for c in classified if c["severity"] == "P1"]),
            "sla_breached": len(breached_list),
            "sla_at_risk": len(at_risk_list),
            "customer_tickets_today": len(reported_today),
            "customer_tickets_resolved_today": len(resolved_today),
        },
        "sla_risk": sorted(breached_list + at_risk_list, key=lambda c: (not c["breached"], -c["elapsed_hours"])),
        "known_issue_matches": known_issue_matches,
        "resolution_flags": resolution_flags,
        "all_open_classified": classified,
        "customer_reported_issues": issue_cards,
    }
