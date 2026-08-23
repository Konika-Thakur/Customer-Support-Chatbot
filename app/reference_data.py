"""Search-only access to optional generic datasets used for testing and intent ideas."""
import csv
from pathlib import Path
from typing import Any, Dict

from .llm_cache import cached_tool_result

ROOT = Path(__file__).resolve().parents[2]
BITEXT_PATH = ROOT / "Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv"
TEAM_TICKETS_PATH = ROOT / "customer_support_tickets.csv"


def search_reference_data(ctx, dataset: str, query: str, limit: int = 5) -> Dict[str, Any]:
    if ctx.role != "internal":
        return {"error": "internal_only", "message": "Reference testing datasets are available to the support team only."}
    arguments = {"dataset": dataset, "query": query, "limit": min(max(limit, 1), 10)}
    return cached_tool_result(ctx.role, ctx.account_id, "search_reference_data", arguments,
                              lambda: _search_uncached(dataset, query, arguments["limit"]))


def _search_uncached(dataset: str, query: str, limit: int) -> Dict[str, Any]:
    path = BITEXT_PATH if dataset == "customer_intents" else TEAM_TICKETS_PATH if dataset == "team_tickets" else None
    if path is None:
        return {"error": "unknown_dataset", "available": ["customer_intents", "team_tickets"]}
    if not path.exists():
        return {"error": "dataset_not_found", "path": str(path)}

    terms = [term for term in query.lower().split() if term]
    matches = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            searchable = " ".join(row.values()).lower()
            score = sum(term in searchable for term in terms)
            if score:
                matches.append((score, row))
    matches.sort(key=lambda item: item[0], reverse=True)

    if dataset == "customer_intents":
        results = [{k: row.get(k) for k in ("category", "intent", "instruction", "response")} for _, row in matches[:limit]]
    else:
        results = [{k: row.get(k) for k in (
            "Ticket ID", "Product Purchased", "Ticket Type", "Ticket Subject", "Ticket Description",
            "Ticket Status", "Resolution", "Ticket Priority", "Ticket Channel",
        )} for _, row in matches[:limit]]
    return {"dataset": dataset, "results": results,
            "guidance": "Reference-only test data. Do not treat it as ParcelPilot policy or as authoritative account/order data."}
