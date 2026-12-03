# Changelog

## 1.0.0 — 2026-12-04

First complete submission for the Relate by Neo4j Hackathon.

### Added

- Deterministic fictional support dataset: 68 tickets, 12 symptoms, 11 causes, 12 fixes, 11 runbooks, 4 teams.
- Relate graph: Ticket/Product/Component/Symptom/Cause/Fix/Doc/Team nodes and 12 relationship types, including conservative inferred links that require two agreeing tickets.
- Idempotent loader with per-label uniqueness constraints, `MERGE`, stale-edge removal and stale-node cleanup.
- CLI: `build`, `triage`, `similar`, `fix`, `gaps`, `stats`, `ticket`, with human-readable and `--json` output.
- Query layer: free-text symptom/cause matching, cause ranking, current-fix selection with supersession warnings, similar tickets, coverage gaps.
- Local web explorer backed by live read-only Relate queries (`web/`).
- GitHub Pages static demo with an exported `graph.json` snapshot (`docs/`).
- Named-tool stdio MCP server with six tools, host configs and Cypher recipes (`mcp/`).
- Setup and demo scripts, MIT license, CI workflow, Devpost submission text.
- 28 pytest tests covering the dataset, graph derivation, loader idempotency, query semantics, CLI and MCP.

### Design notes

- No LLM, no paid service and no API key at runtime; matching is deterministic token overlap.
- The dataset is synthetic and clearly labelled; no real customer data is included.
- One Relate single-file store per submission, committed as `graph/support.rl`.
