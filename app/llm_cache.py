"""Local, account-scoped cache for ParcelPilot knowledge and tool results.

This is intentionally a small file-backed cache for the demo. It avoids sending
the same document/record context to the LLM repeatedly while keeping customer
results separated by role and account.
"""
import hashlib
import json
import threading
import csv
from pathlib import Path
from typing import Any, Callable, Dict

from .data import ACCOUNTS, DOCS, ORDERS, SNAPSHOT, TICKETS

CACHE_VERSION = "parcelpilot-knowledge-v1"
CACHE_PATH = Path(__file__).resolve().parents[1] / ".cache" / "knowledge_cache.json"
GROQ_CACHE_PATH = Path(__file__).resolve().parents[1] / ".cache" / "groq_knowledge_cache.json"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
_LOCK = threading.RLock()


def _read() -> Dict[str, Any]:
    if not CACHE_PATH.exists():
        return {"version": CACHE_VERSION, "knowledge": {}, "tool_results": {}}
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": CACHE_VERSION, "knowledge": {}, "tool_results": {}}


def _write(cache: Dict[str, Any]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = CACHE_PATH.with_suffix(".tmp")
    temp_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temp_path.replace(CACHE_PATH)


def prime_knowledge_cache() -> None:
    """Persist the current structured data and document chunks for local reuse."""
    with _LOCK:
        cache = _read()
        cache["version"] = CACHE_VERSION
        cache["knowledge"] = {
            "snapshot": SNAPSHOT.isoformat(),
            "accounts": ACCOUNTS,
            "orders": ORDERS,
            "tickets": TICKETS,
            "documents": DOCS,
        }
        _write(cache)
        _write_full_groq_cache()


def _read_csv(path: Path) -> list[Dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_assessment_workbook(path: Path) -> Dict[str, Any]:
    """Read the workbook into JSON-friendly rows for the local cache."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        return {"error": "openpyxl is not installed", "path": str(path)}
    if not path.exists():
        return {"error": "workbook not found", "path": str(path)}
    workbook = load_workbook(path, read_only=True, data_only=True)
    result: Dict[str, Any] = {}
    for sheet in workbook.worksheets:
        rows = list(sheet.values)
        if not rows:
            result[sheet.title] = []
            continue
        headers = [str(value) if value is not None else "" for value in rows[0]]
        result[sheet.title] = [
            {headers[i]: row[i] if i < len(row) else None for i in range(len(headers))}
            for row in rows[1:]
        ]
    workbook.close()
    return result


def _write_full_groq_cache() -> None:
    """Persist every requested source for local retrieval across Groq requests."""
    sources = {
        "assessment_workbook": PROJECT_ROOT / "data_pack" / "ParcelPilot_Assessment_Data.xlsx",
        "team_tickets_csv": PROJECT_ROOT / "customer_support_tickets.csv",
        "customer_intents_csv": PROJECT_ROOT / "Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv",
    }
    full_cache = {
        "provider": "groq",
        "description": "Local application cache. Groq receives retrieved context, not this entire file.",
        "sources": {name: str(path) for name, path in sources.items()},
        "data": {
            "assessment_workbook": _read_assessment_workbook(sources["assessment_workbook"]),
            "team_tickets_csv": _read_csv(sources["team_tickets_csv"]),
            "customer_intents_csv": _read_csv(sources["customer_intents_csv"]),
        },
    }
    GROQ_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = GROQ_CACHE_PATH.with_suffix(".tmp")
    temp_path.write_text(json.dumps(full_cache, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temp_path.replace(GROQ_CACHE_PATH)


def cached_tool_result(role: str, account_id: str | None, tool_name: str,
                       arguments: Dict[str, Any], producer: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    """Return an account-scoped cached result, or calculate and save it."""
    identity = {
        "version": CACHE_VERSION,
        "role": role,
        "account_id": account_id,
        "tool": tool_name,
        "arguments": arguments,
    }
    cache_key = hashlib.sha256(json.dumps(identity, sort_keys=True, default=str).encode()).hexdigest()
    with _LOCK:
        cache = _read()
        hit = cache.get("tool_results", {}).get(cache_key)
        if hit is not None:
            return hit

    result = producer()
    with _LOCK:
        cache = _read()
        cache.setdefault("tool_results", {})[cache_key] = result
        _write(cache)
    return result
