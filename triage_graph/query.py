"""Triage queries over the Relate graph.

Each query runs parameterized Cypher against the read-only store and returns
plain dictionaries shared by the CLI, the web explorer, and MCP recipes.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .relate import run_query

MAX_DEPTH = 50
STOPWORDS = {
    "a", "an", "and", "are", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "of", "on", "or", "our", "the", "to", "was", "we",
    "with", "customer", "reports", "issue", "problem", "please", "help",
}


class QueryError(RuntimeError):
    pass


class NotFound(QueryError):
    pass


def tokens(text: str) -> Set[str]:
    """Normalize free text into searchable tokens (no external NLP)."""
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    return {word for word in words if len(word) > 2 and word not in STOPWORDS}


def _symptoms(database: str) -> List[Dict[str, object]]:
    return run_query(
        database,
        "MATCH (s:Symptom) RETURN s.key AS key, s.name AS name, "
        "s.description AS description ORDER BY name",
    )


def _causes(database: str) -> List[Dict[str, object]]:
    return run_query(
        database,
        "MATCH (c:Cause) RETURN c.key AS key, c.name AS name, "
        "c.description AS description ORDER BY name",
    )


def _superseded(database: str) -> Dict[str, Dict[str, object]]:
    rows = run_query(
        database,
        "MATCH (new:Fix)-[:SUPERSEDES]->(old:Fix) "
        "RETURN old.key AS old, new.key AS new, new.title AS title, "
        "new.effective AS effective",
    )
    return {str(row["old"]): row for row in rows}


def _docs_for(database: str, fix_keys: Sequence[str]) -> Dict[str, Dict[str, object]]:
    if not fix_keys:
        return {}
    rows = run_query(
        database,
        "MATCH (f:Fix)-[:DOCUMENTED_IN]->(d:Doc) "
        "WHERE f.key IN $payload.keys "
        "RETURN f.key AS fix, d.key AS key, d.title AS title, d.section AS section",
        payload={"keys": list(fix_keys)},
    )
    return {str(row["fix"]): row for row in rows}


def _match_entities(
    text: str, entities: Sequence[Dict[str, object]]
) -> List[Dict[str, object]]:
    query_tokens = tokens(text)
    matched = []
    for entity in entities:
        name_tokens = tokens(str(entity.get("name", "")))
        overlap = query_tokens & name_tokens
        description_tokens = tokens(str(entity.get("description", "")))
        soft_overlap = query_tokens & description_tokens
        if overlap or len(soft_overlap) >= 2:
            item = dict(entity)
            item["score"] = len(overlap) * 2 + len(soft_overlap)
            matched.append(item)
    return sorted(matched, key=lambda item: -int(item["score"]))


def triage(database: str, text: str, limit: int = 8) -> Dict[str, object]:
    """Recommend a root cause and fix for a free-text support description."""
    matched_symptoms = _match_entities(text, _symptoms(database))
    matched_causes = _match_entities(text, _causes(database))
    symptom_keys = [str(row["key"]) for row in matched_symptoms]
    cause_keys = [str(row["key"]) for row in matched_causes]

    if not symptom_keys and not cause_keys:
        return {
            "query": text,
            "matched_symptoms": [],
            "matched_causes": [],
            "causes": [],
            "tickets": [],
            "recommendation": None,
            "message": (
                "No known symptom or cause matched the text. Try one of: "
                + ", ".join(str(row["name"]) for row in _symptoms(database))
            ),
        }

    clauses = []
    if symptom_keys:
        clauses.append("(t)-[:REPORTS]->(s:Symptom) WHERE s.key IN $payload.symptoms")
    else:
        clauses.append("(t)-[:DIAGNOSED_AS]->(s:Cause) WHERE s.key IN $payload.symptoms")
    statement = (
        "MATCH " + clauses[0] + "\n"
        "OPTIONAL MATCH (t)-[:DIAGNOSED_AS]->(c:Cause)\n"
        "OPTIONAL MATCH (t)-[:RESOLVED_BY]->(f:Fix)\n"
        "OPTIONAL MATCH (c)-[:HANDLED_BY]->(team:Team)\n"
        "RETURN t.key AS ticket, t.title AS title, t.status AS status, "
        "t.severity AS severity, s.name AS symptom, "
        "c.key AS cause_key, c.name AS cause, "
        "f.key AS fix_key, f.title AS fix, f.verified AS verified, "
        "f.effective AS effective, f.success_count AS success_count, "
        "team.name AS team "
        "ORDER BY ticket"
    )
    rows = run_query(
        database,
        statement,
        payload={"symptoms": symptom_keys or cause_keys},
    )

    outdated = _superseded(database)
    causes: Dict[str, Dict[str, object]] = {}
    tickets_seen: Set[str] = set()
    ticket_rows: List[Dict[str, object]] = []

    for row in rows:
        ticket_rows.append({
            "key": row["ticket"], "title": row["title"], "status": row["status"],
            "severity": row["severity"], "symptom": row["symptom"],
            "cause": row["cause"], "fix": row["fix"],
        })
        if row["ticket"] in tickets_seen:
            continue
        tickets_seen.add(str(row["ticket"]))
        cause_key = row.get("cause_key")
        if not cause_key:
            continue
        item = causes.setdefault(str(cause_key), {
            "key": str(cause_key),
            "name": row["cause"],
            "tickets": 0,
            "severities": Counter(),
            "fixes": Counter(),
            "team": row["team"],
            "symptoms": set(),
        })
        item["tickets"] = int(item["tickets"]) + 1
        item["severities"][str(row["severity"])] += 1  # type: ignore[index]
        item["symptoms"].add(str(row["symptom"]))
        if row.get("fix_key") and row.get("status") == "resolved":
            item["fixes"][str(row["fix_key"])] += 1  # type: ignore[index]

    ranked = []
    total = max(len(tickets_seen), 1)
    for item in sorted(causes.values(), key=lambda value: (-int(value["tickets"]), str(value["name"]))):
        fix_candidates = item["fixes"]  # type: ignore[assignment]
        best_fix = None
        if fix_candidates:
            def fix_rank(fix_key: str) -> Tuple[int, int]:
                row = next(
                    (candidate for candidate in rows if candidate.get("fix_key") == fix_key),
                    {},
                )
                verified = 1 if row.get("verified") else 0
                current = 0 if fix_key in outdated else 1
                return (verified, current * int(row.get("success_count") or 0))
            best_fix = max(fix_candidates, key=fix_rank)  # type: ignore[arg-type]
        fix_row = next(
            (candidate for candidate in rows if candidate.get("fix_key") == best_fix),
            None,
        ) if best_fix else None
        ranked.append({
            "key": item["key"],
            "name": item["name"],
            "ticket_count": item["tickets"],
            "confidence": round(int(item["tickets"]) / total, 2),
            "severities": dict(item["severities"]),
            "symptoms": sorted(item["symptoms"]),  # type: ignore[arg-type]
            "team": item["team"],
            "recommended_fix": {
                "key": best_fix,
                "title": fix_row.get("fix") if fix_row else None,
                "verified": bool(fix_row.get("verified")) if fix_row else False,
                "effective": fix_row.get("effective") if fix_row else None,
                "success_count": fix_row.get("success_count") if fix_row else None,
                "superseded_by": outdated.get(str(best_fix), {}).get("new") if best_fix else None,
            } if best_fix else None,
            "alternative_fixes": [key for key in fix_candidates if key != best_fix],  # type: ignore[union-attr]
        })

    recommended_fix = ranked[0]["recommended_fix"] if ranked else None
    docs = _docs_for(
        database,
        [str(recommended_fix["key"])] if recommended_fix and recommended_fix.get("key") else [],
    )
    doc_row = docs.get(str(recommended_fix["key"])) if recommended_fix else None

    return {
        "query": text,
        "matched_symptoms": [
            {"key": row["key"], "name": row["name"]} for row in matched_symptoms
        ],
        "matched_causes": [
            {"key": row["key"], "name": row["name"]} for row in matched_causes
        ],
        "causes": ranked[:limit],
        "tickets": ticket_rows[:30],
        "recommendation": {
            "cause": ranked[0]["name"] if ranked else None,
            "team": ranked[0]["team"] if ranked else None,
            "confidence": ranked[0]["confidence"] if ranked else None,
            "fix": recommended_fix,
            "doc": doc_row,
        } if ranked else None,
        "counts": {
            "tickets": len(tickets_seen),
            "causes": len(ranked),
            "symptoms": len(symptom_keys),
        },
    }


def similar(database: str, ticket_key: str, limit: int = 20) -> Dict[str, object]:
    """Find tickets sharing a symptom, cause, product, or component."""
    rows = run_query(
        database,
        "MATCH (t:Ticket {key: $payload.key})\n"
        "OPTIONAL MATCH (t)-[:REPORTS|DIAGNOSED_AS|ABOUT|IN_COMPONENT]-(shared)\n"
        "OPTIONAL MATCH (other:Ticket)-[:REPORTS|DIAGNOSED_AS|ABOUT|IN_COMPONENT]->(shared)\n"
        "WHERE other.key <> t.key\n"
        "WITH t, other, count(DISTINCT shared) AS shared_count\n"
        "WHERE other IS NOT NULL\n"
        "RETURN other.key AS key, other.title AS title, other.status AS status, "
        "other.severity AS severity, shared_count AS shared\n"
        "ORDER BY shared DESC, key LIMIT $payload.limit",
        payload={"key": ticket_key, "limit": limit},
    )
    return {"ticket": ticket_key, "similar": rows, "counts": {"similar": len(rows)}}


def fixes_for(database: str, term: str, limit: int = 10) -> Dict[str, object]:
    """List fixes for a symptom or cause name, including outdated ones."""
    matched = _match_entities(term, _causes(database))
    keys = [str(row["key"]) for row in matched]
    if not keys:
        return {"term": term, "fixes": [], "message": "No cause matched that term."}
    rows = run_query(
        database,
        "MATCH (f:Fix)-[:FIXES]->(c:Cause)\n"
        "WHERE c.key IN $payload.keys\n"
        "OPTIONAL MATCH (f)-[:DOCUMENTED_IN]->(d:Doc)\n"
        "OPTIONAL MATCH (new:Fix)-[:SUPERSEDES]->(f)\n"
        "RETURN f.key AS key, f.title AS title, f.steps AS steps, "
        "f.verified AS verified, f.effective AS effective, "
        "f.success_count AS success_count, c.name AS cause, "
        "d.title AS doc, new.key AS superseded_by\n"
        "ORDER BY f.verified DESC, f.success_count DESC LIMIT $payload.limit",
        payload={"keys": keys, "limit": limit},
    )
    return {"term": term, "fixes": rows, "counts": {"fixes": len(rows)}}


def gaps(database: str) -> Dict[str, object]:
    """Find unresolved tickets, causes without fixes, and outdated fixes."""
    unresolved = run_query(
        database,
        "MATCH (t:Ticket) WHERE t.status = 'investigating' "
        "RETURN t.key AS key, t.title AS title, t.severity AS severity, "
        "t.created AS created ORDER BY key",
    )
    # Relate does not evaluate a chained multi-hop negative pattern here, so
    # assemble the coverage picture from three simple statements.
    all_symptoms = run_query(
        database,
        "MATCH (s:Symptom) RETURN s.key AS key, s.name AS name ORDER BY name",
    )
    indicated = run_query(
        database,
        "MATCH (s:Symptom)-[r:INDICATES]->(c:Cause) "
        "RETURN s.key AS symptom, c.key AS cause, r.tickets AS tickets",
    )
    verified_fixes = run_query(
        database,
        "MATCH (f:Fix)-[:FIXES]->(c:Cause) "
        "WHERE f.verified = true RETURN c.key AS cause, f.key AS fix",
    )
    covered_causes = {str(row["cause"]) for row in verified_fixes}
    covered_symptoms = {
        str(row["symptom"]) for row in indicated if str(row["cause"]) in covered_causes
    }
    uncovered = [
        {"key": row["key"], "name": row["name"]}
        for row in all_symptoms if str(row["key"]) not in covered_symptoms
    ]
    outdated = run_query(
        database,
        "MATCH (new:Fix)-[:SUPERSEDES]->(old:Fix) "
        "RETURN old.key AS old, new.key AS new, new.title AS title, "
        "new.effective AS effective",
    )
    return {
        "unresolved_tickets": unresolved,
        "symptoms_without_verified_fix": uncovered,
        "superseded_fixes": outdated,
        "counts": {
            "unresolved_tickets": len(unresolved),
            "uncovered_symptoms": len(uncovered),
            "superseded_fixes": len(outdated),
        },
    }


def ticket(database: str, key: str) -> Dict[str, object]:
    """Show one ticket and everything connected to it."""
    rows = run_query(
        database,
        "MATCH (t:Ticket {key: $payload.key})\n"
        "OPTIONAL MATCH (t)-[r]->(neighbor)\n"
        "RETURN t.key AS key, t.title AS title, t.body AS body, "
        "t.status AS status, t.severity AS severity, t.created AS created, "
        "t.tier AS tier, t.channel AS channel, "
        "type(r) AS relationship, labels(neighbor)[0] AS label, "
        "neighbor.name AS name, neighbor.key AS neighbor_key "
        "ORDER BY relationship, name",
        payload={"key": key},
    )
    if not rows:
        raise NotFound("ticket %r not found" % key)
    first = rows[0]
    connections = [
        {
            "relationship": row.get("relationship"),
            "label": row.get("label"),
            "name": row.get("name"),
            "key": row.get("neighbor_key"),
        }
        for row in rows if row.get("neighbor_key")
    ]
    return {
        "key": first["key"],
        "title": first["title"],
        "body": first["body"],
        "status": first["status"],
        "severity": first["severity"],
        "created": first["created"],
        "tier": first["tier"],
        "channel": first["channel"],
        "connections": connections,
    }


def stats(database: str) -> Dict[str, object]:
    nodes = run_query(
        database,
        "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS count ORDER BY label",
    )
    edges = run_query(
        database,
        "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS count ORDER BY type",
    )
    return {
        "nodes": {str(row["label"]): int(row["count"]) for row in nodes},
        "edges": {str(row["type"]): int(row["count"]) for row in edges},
    }


def all_graph_data(database: str) -> Dict[str, object]:
    """Return the whole graph for the browser explorer and static demo."""
    nodes = run_query(
        database,
        "MATCH (n) RETURN n.key AS key, labels(n)[0] AS label, "
        "n.name AS name, n.title AS title, n.status AS status, "
        "n.severity AS severity, n.verified AS verified, "
        "n.success_count AS success_count, n.description AS description, "
        "n.steps AS steps, n.section AS section, n.effective AS effective "
        "ORDER BY label, key",
    )
    edges = run_query(
        database,
        "MATCH (a)-[r]->(b) RETURN a.key AS source, b.key AS target, "
        "type(r) AS type, r.tickets AS tickets, r.effective AS effective "
        "ORDER BY type, source, target",
    )
    return {"nodes": nodes, "edges": edges, "stats": stats(database)}
