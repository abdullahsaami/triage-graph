# Devpost submission — copy/paste ready

No API keys are used by this project.

## Title

triage-graph — find the right fix by following connections

## One-line description

An AI support agent walks a Relate graph of past tickets, symptoms, root causes and fixes to recommend the exact resolution — instead of guessing from text search.

## Tell us about your project

Support teams answer new tickets with text search, but the answer is usually not in any single ticket. It lives in the connections: this symptom was seen before, those tickets shared a root cause, that cause has a verified fix, and the fix is documented in a runbook — or was recently superseded.

triage-graph loads a fictional but realistic support history into one Relate graph and exposes those connections. A free-text ticket is matched to known symptoms and causes; Cypher walks from the matching tickets through symptoms and causes to fixes and runbooks. The result ranks likely causes by how many connected tickets support them, recommends the current verified fix, warns when an older fix has been superseded, names the responsible team, and points to the runbook. It also finds similar tickets and reports coverage gaps: unresolved tickets, symptoms with no verified fix, and outdated fixes.

Relate is central, not decorative. The graph is the product: it is a committed single `.rl` file, opened read-only by the CLI, the browser explorer and an MCP server. The queries are Cypher variable-length and multi-hop walks; rebuilds use uniqueness constraints and `MERGE` so the store is idempotent. The tool uses no LLM, no paid service and no API key.

## What connects to what

`Ticket -> Product/Component/Symptom/Cause/Fix/Team`; `Fix -> Doc/Cause`; `Symptom -> Cause` (only when 2+ tickets agree); `Cause -> Team`; `Fix -> Fix` via `SUPERSEDES`; `Ticket -> Ticket` via `DUPLICATE_OF`.

## How it uses Relate

- **Mode:** single file, `graph/support.rl`, committed to the repo.
- **Why:** portable and inspectable by judges; no server, no signup; agents can open it read-only.
- **Engine work:** constraints and `MERGE` for idempotent builds; multi-hop Cypher for triage and similarity; `relate serve --mcp` for generic agent access.

## Setup and run

```bash
# Windows: irm https://relatedb.ai/install.ps1 | iex
curl -sSfL https://relatedb.ai/install.sh | bash
pip install pytest
python -m triage_graph build
python -m triage_graph triage "login loop"
python -m triage_graph triage "webhook retries"
python -m triage_graph gaps
```

Windows shortcuts: `scripts\setup.ps1`, `scripts\demo.ps1`. Full details are in the README.

## Demo

**Interactive demo (no install):** https://abdullahsaami.github.io/triage-graph/

It uses a JSON snapshot exported from the same Relate graph. For live queries, run `scripts/demo.ps1` / `scripts/demo.sh` and open http://localhost:8765. A 1–2 minute screen recording can follow the CLI commands above.

## Relate capabilities / third-party tools / AI tools

Relate CLI, single-file `.rl` store, embedded Cypher, uniqueness constraints and `MERGE`, read-only opens, `relate serve --mcp` (`read_cypher`, `get_schema`), plus a thin stdio MCP server with named tools. Third-party: Python 3.10+ standard library and pytest. AI coding assistance was used during development; no AI service is required at runtime.

## AI-assisted development disclosure

Developed with AI coding assistance; all generated code was reviewed and exercised by the team. The committed graph and test results come from actually running the tool.

## Repository

https://github.com/abdullahsaami/triage-graph — public, tagged `relate` and `relate-neo4j-hackathon`.
