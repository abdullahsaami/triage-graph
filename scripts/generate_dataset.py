"""Generate the deterministic synthetic support dataset used by triage-graph.

The data is fictional: no real customers, tickets, or personal data. It exists
to make the graph interesting: shared symptoms, competing root causes, updated
fixes, duplicates, and genuinely unresolved tickets.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "tickets.json"

PRODUCTS = [
    {"key": "product:Atlas Cloud", "name": "Atlas Cloud"},
    {"key": "product:Orbit Pay", "name": "Orbit Pay"},
    {"key": "product:Lumen CRM", "name": "Lumen CRM"},
]

COMPONENTS = [
    ("Atlas Cloud", "auth"), ("Atlas Cloud", "api"),
    ("Atlas Cloud", "dashboard"), ("Atlas Cloud", "export"),
    ("Orbit Pay", "checkout"), ("Orbit Pay", "billing"),
    ("Orbit Pay", "webhooks"), ("Orbit Pay", "api"),
    ("Lumen CRM", "sync"), ("Lumen CRM", "search"),
    ("Lumen CRM", "notifications"), ("Lumen CRM", "import"),
]

SYMPTOMS = [
    ("login-loop", "login loop", "Session restarts at the sign-in page after credentials are accepted.", "Atlas Cloud", "auth"),
    ("token-refresh-error", "token refresh error", "API calls fail with 401 after an access token expires.", "Atlas Cloud", "api"),
    ("slow-dashboard", "slow dashboard", "Dashboard takes more than 20 seconds to load.", "Atlas Cloud", "dashboard"),
    ("csv-export-empty", "CSV export empty", "Scheduled CSV exports contain headers only.", "Atlas Cloud", "export"),
    ("500-on-checkout", "500 on checkout", "Checkout returns HTTP 500 at payment confirmation.", "Orbit Pay", "checkout"),
    ("invoice-mismatch", "invoice mismatch", "Invoice total does not match the captured payment.", "Orbit Pay", "billing"),
    ("webhook-retries", "webhook retries", "Webhook endpoint receives the same event many times.", "Orbit Pay", "webhooks"),
    ("duplicate-notifications", "duplicate notifications", "The same notification is delivered three or more times.", "Lumen CRM", "notifications"),
    ("sync-stall", "sync stall", "Contact sync stops progressing with no error reported.", "Lumen CRM", "sync"),
    ("search-stale-results", "search stale results", "Search returns records that were deleted or renamed.", "Lumen CRM", "search"),
    ("email-delay", "email delay", "Notification emails arrive 30 or more minutes late.", "Lumen CRM", "notifications"),
    ("2fa-challenge-fails", "2FA challenge fails", "Valid second-factor codes are rejected.", "Atlas Cloud", "auth"),
]

CAUSES = [
    ("expired-session-cookie", "expired session cookie", "Session cookie TTL was shortened without updating the refresh path."),
    ("token-refresh-bug", "token refresh bug", "Refresh token rotation drops the new token on concurrent requests."),
    ("cache-not-invalidated", "cache not invalidated", "Read replica cache survives a deploy and serves old state."),
    ("queue-backlog", "queue backlog", "A stalled worker leaves queued jobs waiting for hours."),
    ("rate-limit-misconfig", "rate limit misconfiguration", "A default limit replaced the tenant-specific override."),
    ("schema-migration-mismatch", "schema migration mismatch", "Application code expects a column that the migration has not added yet."),
    ("webhook-signature-mismatch", "webhook signature mismatch", "Signature verification uses an old secret after rotation."),
    ("idempotency-key-missing", "idempotency key missing", "Retried requests are treated as new operations."),
    ("clock-skew", "clock skew", "Worker clocks drift, so time-window checks reject valid events."),
    ("index-not-rebuilt", "index not rebuilt", "Search index is not rebuilt after a bulk delete."),
    ("permission-grant-revoked", "permission grant revoked", "A scope removal invalidates previously issued grants."),
]

FIXES = [
    ("F-001", "Restore session TTL and clear stale cookies", "Set session TTL back to 24h, clear cookie store, redeploy auth.", True, "2026-02-11", 19, "D-014", ["expired-session-cookie"]),
    ("F-002", "Force cookie clear from the admin console", "Ask the customer to clear cookies manually.", False, "2025-11-03", 4, "D-014", ["expired-session-cookie"]),
    ("F-003", "Serialize refresh token rotation", "Use a per-user lock around refresh token rotation and return the newest token.", True, "2026-03-02", 14, "D-021", ["token-refresh-bug"]),
    ("F-004", "Bump cache version on deploy", "Include the release hash in cache keys so deplays cannot serve stale data.", True, "2026-01-22", 11, "D-008", ["cache-not-invalidated"]),
    ("F-005", "Drain and restart stalled workers", "Pause intake, drain the queue, restart workers, then resume intake.", True, "2026-02-18", 9, "D-011", ["queue-backlog"]),
    ("F-006", "Restore tenant rate-limit overrides", "Re-apply stored per-tenant limits after the config rollout.", True, "2026-04-07", 8, "D-017", ["rate-limit-misconfig"]),
    ("F-007", "Run migration before application rollout", "Order deploy steps so migrations finish first; add a readiness check.", True, "2026-03-19", 7, "D-023", ["schema-migration-mismatch"]),
    ("F-008", "Reload webhook signing secret", "Load the current secret from the vault and replay failed events.", True, "2026-05-04", 12, "D-019", ["webhook-signature-mismatch"]),
    ("F-009", "Enable idempotency keys on retries", "Require an idempotency key header and deduplicate within 24h.", True, "2026-04-28", 10, "D-016", ["idempotency-key-missing"]),
    ("F-010", "Enable NTP on all workers", "Deploy NTP sync and reject events with >30s drift.", True, "2026-02-25", 6, "D-013", ["clock-skew"]),
    ("F-011", "Rebuild search index after bulk deletes", "Trigger a full reindex after bulk import or delete jobs.", True, "2026-06-01", 13, "D-026", ["index-not-rebuilt"]),
    ("F-012", "Re-grant revoked scopes", "Restore the missing scope with an audited grant; add a regression check.", True, "2026-05-16", 5, "D-029", ["permission-grant-revoked"]),
]

DOCS = [
    ("doc:D-008", "Deploy and cache runbook", "Cache invalidation"),
    ("doc:D-011", "Queue operations", "Stalled workers"),
    ("doc:D-013", "Time synchronisation standard", "Worker clocks"),
    ("doc:D-014", "Atlas authentication runbook", "Session handling"),
    ("doc:D-016", "Payment retry policy", "Idempotency"),
    ("doc:D-017", "Rate limit configuration", "Tenant overrides"),
    ("doc:D-019", "Webhook verification", "Secret rotation"),
    ("doc:D-021", "Token rotation design", "Concurrency"),
    ("doc:D-023", "Migration checklist", "Deploy ordering"),
    ("doc:D-026", "Search index operations", "Reindex triggers"),
    ("doc:D-029", "Scopes and grants", "Audit and restore"),
]

TEAMS = ["Auth Team", "Platform Team", "Billing Team", "Integrations Team"]

SYMPTOM_CAUSE = {
    "login-loop": "expired-session-cookie",
    "2fa-challenge-fails": "expired-session-cookie",
    "token-refresh-error": "token-refresh-bug",
    "slow-dashboard": "cache-not-invalidated",
    "csv-export-empty": "queue-backlog",
    "500-on-checkout": "schema-migration-mismatch",
    "invoice-mismatch": "idempotency-key-missing",
    "webhook-retries": "webhook-signature-mismatch",
    "duplicate-notifications": "idempotency-key-missing",
    "sync-stall": "queue-backlog",
    "search-stale-results": "index-not-rebuilt",
    "email-delay": "clock-skew",
}

CAUSE_TEAM = {
    "expired-session-cookie": "Auth Team",
    "token-refresh-bug": "Auth Team",
    "permission-grant-revoked": "Auth Team",
    "cache-not-invalidated": "Platform Team",
    "queue-backlog": "Platform Team",
    "clock-skew": "Platform Team",
    "index-not-rebuilt": "Platform Team",
    "schema-migration-mismatch": "Billing Team",
    "idempotency-key-missing": "Billing Team",
    "webhook-signature-mismatch": "Integrations Team",
    "rate-limit-misconfig": "Integrations Team",
}

SEVERITIES = ["low", "medium", "high", "critical"]
TIERS = ["starter", "business", "enterprise"]
CHANNELS = ["email", "chat", "phone"]


def slug(value: str) -> str:
    return value.lower().replace(" ", "-")


def build() -> dict:
    rng = random.Random(7)
    components = [
        {
            "key": "component:%s::%s" % (product, name),
            "name": name,
            "product": "product:%s" % product,
        }
        for product, name in COMPONENTS
    ]
    component_by_product: dict[str, list[dict]] = {}
    for component in components:
        component_by_product.setdefault(component["product"], []).append(component)

    causes = [
        {"key": "cause:%s" % key, "name": name, "description": description}
        for key, name, description in CAUSES
    ]
    symptoms = [
        {"key": "symptom:%s" % key, "name": name, "description": description}
        for key, name, description, _, _ in SYMPTOMS
    ]
    docs = [{"key": key, "title": title, "section": section} for key, title, section in DOCS]
    fixes = [
        {
            "key": "fix:%s" % fid,
            "title": title,
            "steps": steps,
            "verified": verified,
            "effective": effective,
            "success_count": success,
            "doc": "doc:%s" % doc,
            "causes": ["cause:%s" % cause for cause in fix_causes],
            "supersedes": ["fix:F-002"] if fid == "F-001" else [],
        }
        for fid, title, steps, verified, effective, success, doc, fix_causes in FIXES
    ]
    teams = [{"key": "team:%s" % name, "name": name} for name in TEAMS]

    tickets = []
    number = 1001
    for symptom_key, symptom_name, _, product_name, component_name in SYMPTOMS:
        product_key = "product:%s" % product_name
        component_key = "component:%s::%s" % (product_name, component_name)
        cause_key = "cause:%s" % SYMPTOM_CAUSE[symptom_key]
        team_key = "team:%s" % CAUSE_TEAM[SYMPTOM_CAUSE[symptom_key]]
        primary_fix = next(
            fix["key"] for fix in fixes
            if cause_key in fix["causes"] and fix["verified"]
        )
        ticket_count = 2 if symptom_key == "2fa-challenge-fails" else 6
        for index in range(ticket_count):
            key = "T-%d" % number
            number += 1
            unresolved = symptom_key == "2fa-challenge-fails" or (
                index == 5 and symptom_key in {"slow-dashboard", "sync-stall", "email-delay"}
            )
            status = "investigating" if unresolved else "resolved"
            is_duplicate = index == 4
            fixes_for_ticket = [] if status != "resolved" else [primary_fix]
            title_variants = [
                "%s on %s %s" % (symptom_name.title(), product_name, component_name),
                "%s after latest %s release" % (symptom_name.title(), component_name),
                "Customer cannot complete %s workflow" % component_name,
                "Intermittent %s reported" % symptom_name,
                "Repeated %s incident" % symptom_name,
                "%s still happening" % symptom_name.title(),
            ]
            body = (
                "Synthetic ticket. Customer reports %s while using %s %s. "
                "Steps observed: sign in, open %s, repeat the action twice. "
                "No customer identifiers are included in this dataset."
                % (symptom_name, product_name, component_name, component_name)
            )
            ticket = {
                "key": key,
                "title": title_variants[index],
                "body": body,
                "product": product_key,
                "component": component_key,
                "severity": rng.choice(SEVERITIES),
                "status": status,
                "created": "2026-%02d-%02d" % (rng.randint(1, 8), rng.randint(1, 28)),
                "tier": rng.choice(TIERS),
                "channel": rng.choice(CHANNELS),
                "symptoms": ["symptom:%s" % symptom_key],
                "causes": [cause_key] if status == "resolved" else [],
                "fixes": fixes_for_ticket,
                "duplicate_of": None,
                "team": team_key,
            }
            if is_duplicate:
                ticket["status"] = "duplicate"
                ticket["duplicate_of"] = "T-%d" % (number - 5)
                ticket["fixes"] = []
                ticket["causes"] = [cause_key]
            tickets.append(ticket)

    return {
        "repo": "synthetic-support-history-2026",
        "description": "Fictional support history used as a Relate graph demo. No real customer data.",
        "products": PRODUCTS,
        "components": components,
        "symptoms": symptoms,
        "causes": causes,
        "fixes": fixes,
        "docs": docs,
        "teams": teams,
        "tickets": tickets,
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    data = build()
    OUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("wrote %s: %d tickets, %d symptoms, %d causes, %d fixes" % (
        OUT, len(data["tickets"]), len(data["symptoms"]),
        len(data["causes"]), len(data["fixes"]),
    ))


if __name__ == "__main__":
    main()
