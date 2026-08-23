"""Small persistent store for customer-reported issues."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ISSUES_PATH = Path(__file__).resolve().parents[1] / ".cache" / "issues.json"
_LOCK = threading.RLock()


def _priority(summary: str, details: str) -> str:
    text = f"{summary} {details}".lower()
    if any(term in text for term in ("outage", "http 500", "every user", "security", "exposure", "cannot create")):
        return "P1"
    if any(term in text for term in ("late", "delay", "fails", "failure", "unavailable", "not picked")):
        return "P2"
    return "P3"


def _read() -> List[Dict[str, Any]]:
    if not ISSUES_PATH.exists():
        return []
    try:
        return json.loads(ISSUES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def create_issue(payload: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        issues = _read()
        issue = {
            "issue_id": f"ISSUE-{len(issues) + 1:04d}",
            "ticket_id": f"TKT-NEW-{len(issues) + 1:04d}",
            "status": "open",
            "priority": _priority(payload.get("summary", ""), payload.get("details", "")),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "recommended_next_step": "Review the linked order, account agreement, current policy, and applicable known issue before responding.",
            **payload,
        }
        ISSUES_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = ISSUES_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(issues + [issue], indent=2, default=str), encoding="utf-8")
        temp.replace(ISSUES_PATH)
        return issue


def list_issues() -> List[Dict[str, Any]]:
    with _LOCK:
        return _read()


def resolve_issue(issue_id: str, resolution: str) -> Dict[str, Any] | None:
    with _LOCK:
        issues = _read()
        for issue in issues:
            if issue["issue_id"] == issue_id:
                issue["status"] = "resolved"
                issue["resolution"] = resolution
                issue["resolved_at"] = datetime.now(timezone.utc).isoformat()
                temp = ISSUES_PATH.with_suffix(".tmp")
                temp.write_text(json.dumps(issues, indent=2, default=str), encoding="utf-8")
                temp.replace(ISSUES_PATH)
                return issue
    return None
