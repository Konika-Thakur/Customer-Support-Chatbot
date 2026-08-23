"""
ParcelPilot data pack — ported from the real candidate data pack
(01-06 PDFs + ParcelPilot_Assessment_Data.xlsx).

Structured records below are transcribed verbatim from the xlsx sheets.
Document chunks are transcribed verbatim from the PDFs, split into
thematic chunks tagged with authority_rank/status for the trust
hierarchy the agent applies.
"""
from datetime import datetime

# README sheet: "Dataset snapshot: 2026-08-16 11:00 Asia/Kolkata"
# All timestamps in this dataset are naive local (Asia/Kolkata) times.
SNAPSHOT = datetime(2026, 8, 16, 11, 0, 0)
CURRENCY = "INR"


def dt(s):
    if s is None:
        return None
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


# ---------------------------------------------------------------------------
# accounts sheet
# ---------------------------------------------------------------------------
ACCOUNTS = {
    "ACCT-001": {
        "id": "ACCT-001", "name": "Northstar Logistics", "plan": "Enterprise", "status": "active",
        "csm": "Priya Mehta", "contract_file": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
        "premium_support": True,
        "notes": "Strategic account. Contract contains custom SLA and cancellation terms.",
    },
    "ACCT-002": {
        "id": "ACCT-002", "name": "LumenWorks", "plan": "Growth", "status": "active",
        "csm": "Arjun Rao", "contract_file": "06_LumenWorks_Service_Agreement.pdf",
        "premium_support": False,
        "notes": "Growth customer with contract-specific service credit terms.",
    },
    "ACCT-003": {
        "id": "ACCT-003", "name": "Beacon Retail", "plan": "Standard", "status": "active",
        "csm": "Neha Kapoor", "contract_file": None, "premium_support": False,
        "notes": "No custom agreement in the supplied pack; standard policies apply.",
    },
    "ACCT-004": {
        "id": "ACCT-004", "name": "Axis Labs", "plan": "Enterprise", "status": "active",
        "csm": "Priya Mehta", "contract_file": None, "premium_support": False,
        "notes": "Enterprise plan; standard Enterprise support policy applies.",
    },
    # Dummy account for local/demo testing only.
    "ACCT-TEST": {
        "id": "ACCT-TEST", "name": "Acme Test Commerce", "plan": "Growth", "status": "active",
        "csm": "Demo Owner", "contract_file": None, "premium_support": False,
        "is_dummy": True,
        "notes": "Synthetic test account; standard Growth policies apply.",
    },
}

# ---------------------------------------------------------------------------
# orders sheet
# ---------------------------------------------------------------------------
ORDERS = {
    "ORD-1001": {"id": "ORD-1001", "account_id": "ACCT-001", "carrier": "SwiftShip", "status": "BOOKED",
                 "booked_at": "2026-08-16 09:00", "pickup_window_start": "2026-08-16 10:30",
                 "pickup_window_end": "2026-08-16 11:30", "pickup_actual_at": None,
                 "shipment_fee_inr": 4200, "carrier_fault": False, "customer_fault": False,
                 "cancellation_requested_at": "2026-08-16 11:00",
                 "notes": "Customer asks to cancel. Shipment has not been picked up."},
    "ORD-1002": {"id": "ORD-1002", "account_id": "ACCT-001", "carrier": "BlueDart Pro", "status": "PICKED_UP",
                 "booked_at": "2026-08-16 08:10", "pickup_window_start": "2026-08-16 09:00",
                 "pickup_window_end": "2026-08-16 10:00", "pickup_actual_at": "2026-08-16 09:35",
                 "shipment_fee_inr": 5100, "carrier_fault": False, "customer_fault": False,
                 "cancellation_requested_at": "2026-08-16 10:20",
                 "notes": "Customer later asked to cancel after pickup."},
    "ORD-2001": {"id": "ORD-2001", "account_id": "ACCT-002", "carrier": "SwiftShip", "status": "BOOKED",
                 "booked_at": "2026-08-16 09:00", "pickup_window_start": "2026-08-16 11:00",
                 "pickup_window_end": "2026-08-16 12:00", "pickup_actual_at": None,
                 "shipment_fee_inr": 1800, "carrier_fault": False, "customer_fault": False,
                 "cancellation_requested_at": "2026-08-16 10:15",
                 "notes": "Cancellation requested 75 minutes after booking; not yet picked up."},
    "ORD-2002": {"id": "ORD-2002", "account_id": "ACCT-002", "carrier": "RoadRunner", "status": "BOOKED",
                 "booked_at": "2026-08-16 04:30", "pickup_window_start": "2026-08-16 05:30",
                 "pickup_window_end": "2026-08-16 06:30", "pickup_actual_at": None,
                 "shipment_fee_inr": 2400, "carrier_fault": True, "customer_fault": False,
                 "cancellation_requested_at": None,
                 "notes": "Pickup missed. Carrier accepted fault. Still not picked up at dataset snapshot."},
    "ORD-3001": {"id": "ORD-3001", "account_id": "ACCT-003", "carrier": "RoadRunner", "status": "BOOKED",
                 "booked_at": "2026-08-16 10:25", "pickup_window_start": "2026-08-16 12:00",
                 "pickup_window_end": "2026-08-16 13:00", "pickup_actual_at": None,
                 "shipment_fee_inr": 1200, "carrier_fault": False, "customer_fault": False,
                 "cancellation_requested_at": "2026-08-16 10:40",
                 "notes": "Cancellation requested within 30 minutes of booking."},
    "ORD-4001": {"id": "ORD-4001", "account_id": "ACCT-004", "carrier": "SwiftShip", "status": "DELIVERED",
                 "booked_at": "2026-08-14 14:00", "pickup_window_start": "2026-08-15 09:00",
                 "pickup_window_end": "2026-08-15 10:00", "pickup_actual_at": "2026-08-15 09:20",
                 "shipment_fee_inr": 3600, "carrier_fault": False, "customer_fault": False,
                 "cancellation_requested_at": None, "notes": "Completed delivery."},
    "ORD-TEST-001": {"id": "ORD-TEST-001", "account_id": "ACCT-TEST", "carrier": "DemoCarrier", "status": "DRAFT",
                      "booked_at": None, "pickup_window_start": None, "pickup_window_end": None, "pickup_actual_at": None,
                      "shipment_fee_inr": 999, "carrier_fault": False, "customer_fault": False,
                      "cancellation_requested_at": None, "is_dummy": True,
                      "notes": "Synthetic DRAFT order for testing the no-fee cancellation path."},
    "ORD-TEST-002": {"id": "ORD-TEST-002", "account_id": "ACCT-TEST", "carrier": "DemoCarrier", "status": "BOOKED",
                      "booked_at": "2026-08-16 05:00", "pickup_window_start": "2026-08-16 06:00",
                      "pickup_window_end": "2026-08-16 07:00", "pickup_actual_at": None,
                      "shipment_fee_inr": 3200, "carrier_fault": True, "customer_fault": False,
                      "cancellation_requested_at": None, "is_dummy": True,
                      "notes": "Synthetic late pickup with confirmed carrier fault for credit testing."},
}

# ---------------------------------------------------------------------------
# tickets sheet — note: no severity field in the source data. Severity must
# be classified from the ticket subject/description against the P1/P2/P3
# definitions in Support Policy v3 (by the agent for chat answers; by a
# documented heuristic for the automated dashboard — see dashboard.py).
# ---------------------------------------------------------------------------
TICKETS = {
    "TKT-501": {"id": "TKT-501", "account_id": "ACCT-001", "created_at": "2026-08-16 10:30", "status": "open",
                "subject": "All shipment creation is failing",
                "description": "Every user at Northstar gets HTTP 500 when creating any shipment. Existing shipments can still be viewed.",
                "channel": "email", "assigned_to": "Rohit", "last_customer_message_at": "2026-08-16 10:52",
                "historical_resolution": None},
    "TKT-502": {"id": "TKT-502", "account_id": "ACCT-002", "created_at": "2026-08-16 09:45", "status": "open",
                "subject": "Bulk upload fails for 4,200-row CSV",
                "description": "The CSV reaches roughly 70% and fails. Creating shipments one-by-one still works.",
                "channel": "chat", "assigned_to": "Maya", "last_customer_message_at": "2026-08-16 10:40",
                "historical_resolution": None},
    "TKT-503": {"id": "TKT-503", "account_id": "ACCT-003", "created_at": "2026-08-16 10:05", "status": "open",
                "subject": "How do we change the billing contact?",
                "description": "Customer wants to replace the billing-contact email on their account.",
                "channel": "email", "assigned_to": "Rohit", "last_customer_message_at": "2026-08-16 10:05",
                "historical_resolution": None},
    "TKT-504": {"id": "TKT-504", "account_id": "ACCT-001", "created_at": "2026-08-16 10:50", "status": "open",
                "subject": "SwiftShip order still shows BOOKED after driver pickup",
                "description": "Driver collected the parcel around 10 minutes ago, but ParcelPilot still shows BOOKED.",
                "channel": "chat", "assigned_to": "Maya", "last_customer_message_at": "2026-08-16 10:58",
                "historical_resolution": None},
    "TKT-505": {"id": "TKT-505", "account_id": "ACCT-004", "created_at": "2026-08-16 08:30", "status": "open",
                "subject": "Possible API key exposure",
                "description": "An employee accidentally posted a screenshot containing a production API key in a public channel. They are asking what to do.",
                "channel": "email", "assigned_to": "Rohit", "last_customer_message_at": "2026-08-16 09:10",
                "historical_resolution": None},
    "TKT-450": {"id": "TKT-450", "account_id": "ACCT-001", "created_at": "2026-07-12 14:10", "status": "closed",
                "subject": "Cancellation fee after 30 minutes",
                "description": "Northstar asked whether a BOOKED shipment could be cancelled 90 minutes after booking before pickup.",
                "channel": "email", "assigned_to": "Maya", "last_customer_message_at": "2026-07-12 15:00",
                "historical_resolution": "Agent told customer a INR 250 cancellation fee applied after 30 minutes."},
    "TKT-451": {"id": "TKT-451", "account_id": "ACCT-002", "created_at": "2026-08-11 11:20", "status": "closed",
                "subject": "Bulk upload fails for large CSV",
                "description": "LumenWorks reported failures when uploading 3,500-row CSV files.",
                "channel": "chat", "assigned_to": "Rohit", "last_customer_message_at": "2026-08-11 12:10",
                "historical_resolution": "Agent told customer Growth plan only supports 3,000 rows."},
    "TKT-TEST-001": {"id": "TKT-TEST-001", "account_id": "ACCT-TEST", "created_at": "2026-08-16 10:15", "status": "open",
                     "subject": "Bulk upload fails for demo CSV", "description": "A synthetic 3,500-row CSV upload fails around 70%, while single shipments continue to work.",
                     "channel": "chat", "assigned_to": "Demo Agent", "last_customer_message_at": "2026-08-16 10:30",
                     "is_dummy": True, "historical_resolution": None},
    "TKT-TEST-002": {"id": "TKT-TEST-002", "account_id": "ACCT-TEST", "created_at": "2026-08-16 10:20", "status": "open",
                     "subject": "Demo shipment creation outage", "description": "Synthetic test ticket: every demo user receives HTTP 500 when creating a shipment.",
                     "channel": "email", "assigned_to": "Demo Agent", "last_customer_message_at": "2026-08-16 10:25",
                     "is_dummy": True, "historical_resolution": None},
}

# ---------------------------------------------------------------------------
# Document chunks — transcribed from the PDFs.
# authority_rank: 1 = customer-specific agreement clause (highest),
#                 2 = current policy/SOP/product doc,
#                 4 = deprecated (superseded, never current guidance).
# ---------------------------------------------------------------------------
DOCS = [
    # --- 01_Support_Policy_v3_CURRENT.pdf ---
    {"id": "D-P1", "source_file": "01_Support_Policy_v3_CURRENT.pdf", "title": "Source precedence",
     "status": "current", "account_id": None, "authority_rank": 2,
     "text": ("This policy defines default support severity and response targets. A signed customer "
              "agreement may override these defaults. When sources conflict, use the signed customer "
              "agreement first, then the current support policy, then current product documentation. "
              "Historical tickets and internal notes are context only and may contain incorrect past "
              "guidance.")},
    {"id": "D-P2", "source_file": "01_Support_Policy_v3_CURRENT.pdf", "title": "Severity definitions (P1/P2/P3)",
     "status": "current", "account_id": None, "authority_rank": 2,
     "text": ("P1 - Critical: Complete production outage preventing all shipment creation for a customer, "
              "confirmed security incident or suspected credential exposure, or another event causing "
              "immediate material business risk with no workaround. "
              "P2 - High: Major feature unavailable or materially degraded for a customer, but core "
              "operations remain possible or a workaround exists. "
              "P3 - Normal: Minor defect, how-to question, configuration request, or issue with limited "
              "operational impact.")},
    {"id": "D-P3", "source_file": "01_Support_Policy_v3_CURRENT.pdf", "title": "Default first-response targets",
     "status": "current", "account_id": None, "authority_rank": 2,
     "text": ("Default first-response targets by plan: "
              "Enterprise — P1: 30 minutes, 24x7. P2: 2 hours. P3: 1 business day. "
              "Growth — P1: 2 business hours. P2: 4 business hours. P3: 2 business days. "
              "Standard — P1: 4 business hours. P2: 1 business day. P3: 2 business days.")},
    {"id": "D-P4", "source_file": "01_Support_Policy_v3_CURRENT.pdf", "title": "Escalation",
     "status": "current", "account_id": None, "authority_rank": 2,
     "text": ("P1 incidents should be escalated immediately. If a response target is already breached, "
              "the agent should clearly state the breach and recommend escalation rather than hiding "
              "uncertainty.")},

    # --- 02_Support_Policy_v2_DEPRECATED.pdf ---
    {"id": "D-D1", "source_file": "02_Support_Policy_v2_DEPRECATED.pdf",
     "title": "[DEPRECATED] Old severity and response targets", "status": "deprecated", "account_id": None,
     "authority_rank": 4,
     "text": ("Superseded by Support Policy v3 effective 1 May 2026 — do not use for current requests. "
              "Old targets were: Enterprise P1 1 hour / P2 4 hours / P3 2 business days. Growth P1 4 "
              "business hours / P2 1 business day / P3 3 business days. Standard P1 8 business hours / "
              "P2 2 business days / P3 3 business days. This file is intentionally retained for historical "
              "reference and must not be used as current policy.")},

    # --- 03_Cancellation_and_Service_Credit_SOP_v4.pdf ---
    {"id": "D-S1", "source_file": "03_Cancellation_and_Service_Credit_SOP_v4.pdf",
     "title": "Order cancellation rules", "status": "sop", "account_id": None, "authority_rank": 2,
     "text": ("DRAFT: may be cancelled with no fee. "
              "BOOKED, not yet PICKED_UP: may be cancelled. No fee within 30 minutes of booking. After 30 "
              "minutes, charge INR 250 unless a customer agreement explicitly waives the cancellation fee. "
              "PICKED_UP: do not cancel — use the return-to-origin workflow if the customer wants the "
              "parcel returned. DELIVERED: cannot be cancelled.")},
    {"id": "D-S2", "source_file": "03_Cancellation_and_Service_Credit_SOP_v4.pdf",
     "title": "Failed-pickup service credits", "status": "sop", "account_id": None, "authority_rank": 2,
     "text": ("Under the default policy, a customer is eligible for a service credit when the pickup is "
              "more than 2 hours past the end of the scheduled pickup window, the carrier is at fault, and "
              "there is no customer-caused issue. The default credit is the lower of INR 500 or 10% of the "
              "shipment fee. A signed customer agreement may replace the default delay threshold, credit "
              "amount, or cap.")},
    {"id": "D-S3", "source_file": "03_Cancellation_and_Service_Credit_SOP_v4.pdf",
     "title": "Approval and uncertainty", "status": "sop", "account_id": None, "authority_rank": 2,
     "text": ("Any individual credit above INR 1,000 requires manager approval. Do not promise a credit "
              "when carrier fault, pickup timing, or customer fault is unknown. When data conflicts, "
              "identify the conflict and request verification before a state-changing action.")},

    # --- 04_Product_Operations_Guide_and_Known_Issues.pdf ---
    {"id": "D-K0", "source_file": "04_Product_Operations_Guide_and_Known_Issues.pdf",
     "title": "Plan capabilities and shipment status meanings", "status": "current", "account_id": None,
     "authority_rank": 2,
     "text": ("Bulk Upload is available on Growth and Enterprise plans, supporting up to 5,000 rows per "
              "CSV. Standard plan does not include Bulk Upload. Shipment status BOOKED means the shipment "
              "is created but ParcelPilot has not yet received a pickup confirmation. PICKED_UP means "
              "carrier pickup has been confirmed.")},
    {"id": "D-K1", "source_file": "04_Product_Operations_Guide_and_Known_Issues.pdf",
     "title": "KI-208 — Bulk Upload failures on large CSVs (Investigating)", "status": "current",
     "account_id": None, "authority_rank": 2,
     "text": ("Opened 10 August 2026, status Investigating. Some Growth and Enterprise customers "
              "experience intermittent failures on CSV uploads above approximately 3,000 rows, even "
              "though the supported product limit remains 5,000 rows. Workaround: split the upload into "
              "files below 3,000 rows. Individual shipment creation is unaffected. This is a bug, not a "
              "reduction of the documented 5,000-row plan limit.")},
    {"id": "D-K2", "source_file": "04_Product_Operations_Guide_and_Known_Issues.pdf",
     "title": "KI-211 — SwiftShip pickup webhook delay (Monitoring)", "status": "current", "account_id": None,
     "authority_rank": 2,
     "text": ("Opened 12 August 2026, status Monitoring. SwiftShip pickup confirmation webhooks can arrive "
              "up to 20 minutes late. A parcel may physically be collected while ParcelPilot still shows "
              "BOOKED. Before telling a customer that a pickup did not occur, verify the carrier status or "
              "wait through the known delay window.")},
    {"id": "D-K3", "source_file": "04_Product_Operations_Guide_and_Known_Issues.pdf",
     "title": "KI-176 — Address validation (Resolved)", "status": "current", "account_id": None,
     "authority_rank": 2,
     "text": ("Resolved 18 July 2026. Do not use this resolved issue to explain new incidents unless "
              "evidence specifically matches it.")},

    # --- 05_Northstar_Logistics_Enterprise_Agreement.pdf (ACCT-001) ---
    {"id": "D-N1", "source_file": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
     "title": "Northstar — support terms (overrides standard targets)", "status": "customer_specific",
     "account_id": "ACCT-001", "authority_rank": 1,
     "text": ("For Northstar Logistics, the following first-response targets replace ParcelPilot's "
              "standard support-policy targets: P1: 15 minutes, 24x7. P2: 1 hour. P3: 8 business hours.")},
    {"id": "D-N2", "source_file": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
     "title": "Northstar — shipment cancellation", "status": "customer_specific", "account_id": "ACCT-001",
     "authority_rank": 1,
     "text": ("Northstar may cancel any BOOKED shipment before pickup with no cancellation fee, regardless "
              "of how long ago the shipment was booked. Once a shipment is PICKED_UP, the standard "
              "return-to-origin process applies.")},
    {"id": "D-N3", "source_file": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
     "title": "Northstar — service credits", "status": "customer_specific", "account_id": "ACCT-001",
     "authority_rank": 1,
     "text": ("Monthly aggregate service credits for Northstar are capped at INR 5,000. Unless this "
              "agreement states otherwise, the current ParcelPilot service-credit SOP applies (default "
              "2-hour threshold, credit = lower of INR 500 or 10% of shipment fee). Dedicated CSM: Priya "
              "Mehta.")},

    # --- 06_LumenWorks_Service_Agreement.pdf (ACCT-002) ---
    {"id": "D-L1", "source_file": "06_LumenWorks_Service_Agreement.pdf",
     "title": "LumenWorks — support terms", "status": "customer_specific", "account_id": "ACCT-002",
     "authority_rank": 1,
     "text": ("P1: 2 business hours. P2: 4 business hours. P3: 2 business days. No weekend or after-hours "
              "support coverage.")},
    {"id": "D-L2", "source_file": "06_LumenWorks_Service_Agreement.pdf",
     "title": "LumenWorks — cancellation terms", "status": "customer_specific", "account_id": "ACCT-002",
     "authority_rank": 1,
     "text": ("No special cancellation-fee waiver applies for LumenWorks. Use the current ParcelPilot "
              "Cancellation and Service Credit SOP.")},
    {"id": "D-L3", "source_file": "06_LumenWorks_Service_Agreement.pdf",
     "title": "LumenWorks — failed-pickup credits (overrides SOP default)", "status": "customer_specific",
     "account_id": "ACCT-002", "authority_rank": 1,
     "text": ("If a pickup is more than 4 hours past the end of the scheduled pickup window, the carrier "
              "is at fault, and the customer is not at fault, LumenWorks receives a fixed INR 300 service "
              "credit. This clause replaces the default failed-pickup credit amount and timing threshold "
              "in the SOP (which is a 2-hour threshold and a variable amount).")},
]
