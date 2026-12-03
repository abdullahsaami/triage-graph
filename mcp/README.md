# triage-graph MCP server (named tools)

A small MCP server that exposes the useful triage queries as **named tools** over
stdio. It is plain Python standard library — no MCP SDK, no LLM and no API key.
All answers come from the existing read-only Relate store at
`graph/support.rl` via `triage_graph.query`.

## What it does

- Speaks newline-delimited JSON-RPC 2.0 on stdin/stdout (`initialize`,
  `notifications/initialized`, `tools/list`, `tools/call`).
- Writes logs only to stderr; stdout is reserved for one JSON response per
  request.
- Each tool returns JSON text in `content[0].text`, so agents can parse it.
  Failures return the same shape with `isError: true`.

## Run directly

From the project root:

```powershell
cd "S:\AGENTIC AI TEST\RELATEDB\triage-graph"
python -m mcp.server --db graph/support.rl
```

If the `relate` CLI is not on `PATH`, set `RELATE_BIN` (the server also falls
back to `C:\Users\saami\AppData\Local\Programs\relate\relate.exe` when that file
exists):

```powershell
$env:RELATE_BIN = "C:\Users\saami\AppData\Local\Programs\relate\relate.exe"
python -m mcp.server --db "S:\AGENTIC AI TEST\RELATEDB\triage-graph\graph\support.rl"
```

Quick smoke test (it spawns the server, runs `initialize`, `tools/list`,
`triage_ticket` and `coverage_gaps`, then prints the results):

```powershell
python mcp/test_client.py
```

## Host configuration (stdio)

Use absolute paths for both Python and the database: hosts do not start the
process in your project directory.

### OpenCode

In `opencode.json` (project) or `~/.config/opencode/opencode.json` (global).
Current V2 config nests servers under `mcp.servers`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "triage-graph": {
        "type": "local",
        "command": [
          "C:\\ProgramData\\miniconda3\\python.exe",
          "-m",
          "mcp.server",
          "--db",
          "S:\\AGENTIC AI TEST\\RELATEDB\\triage-graph\\graph\\support.rl"
        ],
        "cwd": "S:\\AGENTIC AI TEST\\RELATEDB\\triage-graph",
        "environment": {
          "RELATE_BIN": "C:\\Users\\saami\\AppData\\Local\\Programs\\relate\\relate.exe",
          "PYTHONUNBUFFERED": "1"
        }
      }
    }
  }
}
```

Older OpenCode releases use the flat form `"mcp": { "triage-graph": { ... } }`
with the same server object.

### Claude Desktop

In `%APPDATA%\Claude\claude_desktop_config.json` (Windows) or
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS).
Fully quit and relaunch Claude Desktop after editing.

```json
{
  "mcpServers": {
    "triage-graph": {
      "command": "C:\\ProgramData\\miniconda3\\python.exe",
      "args": [
        "-m",
        "mcp.server",
        "--db",
        "S:\\AGENTIC AI TEST\\RELATEDB\\triage-graph\\graph\\support.rl"
      ],
      "cwd": "S:\\AGENTIC AI TEST\\RELATEDB\\triage-graph",
      "env": {
        "RELATE_BIN": "C:\\Users\\saami\\AppData\\Local\\Programs\\relate\\relate.exe",
        "PYTHONUNBUFFERED": "1"
      }
    }
  }
}
```

## Tools

| Tool | Arguments | Result |
| --- | --- | --- |
| `triage_ticket` | `text` (string, required), `limit` (integer, optional, default 8, max 100) | Matched symptoms/causes, ranked causes with confidence, considered tickets, recommended fix and doc |
| `find_similar` | `ticket` (string, required), `limit` (integer, optional, default 20, max 100) | Tickets sharing a symptom, cause, product or component, with a `shared` count |
| `list_fixes` | `term` (string, required), `limit` (integer, optional, default 10, max 100) | Fixes for a matching cause with steps, verification, successes, runbook and superseding fix |
| `coverage_gaps` | none | Investigating tickets, symptoms without a verified fix, superseded fixes, and counts |
| `graph_stats` | none | Node counts by label and relationship counts by type |
| `get_ticket` | `key` (string, required) | One ticket with all of its connected nodes |

Unknown arguments, missing required arguments, wrong types and out-of-range
limits produce a readable error in `content[0].text` with `isError: true`.
Unknown tool names do the same. Unknown JSON-RPC methods return error `-32601`,
and malformed JSON returns `-32700`.

## Generic Cypher instead

Relate itself can serve generic Cypher tools. Its stdio MCP server exposes
`read_cypher` and `get_schema` (no named triage tools):

```powershell
$env:RELATE_BIN = "C:\Users\saami\AppData\Local\Programs\relate\relate.exe"
& $env:RELATE_BIN serve --mcp stdio --database "S:\AGENTIC AI TEST\RELATEDB\triage-graph\graph\support.rl" --read-only
```

You can also run any recipe below directly:

```powershell
& $env:RELATE_BIN --database "graph/support.rl" --read-only --mode json "<CYPHER>"
```

### Schema cheat sheet

Nodes: `Ticket(key, title, body, status, severity, created, tier, channel)`,
`Symptom(key, name, description)`, `Cause(key, name, description)`,
`Fix(key, title, steps, verified, effective, success_count)`,
`Doc(key, title, section)`, `Product`, `Component`, `Team`.

Relationships:
`(Ticket)-[:REPORTS]->(Symptom)`, `(Ticket)-[:DIAGNOSED_AS]->(Cause)`,
`(Ticket)-[:RESOLVED_BY]->(Fix)`, `(Ticket)-[:ABOUT]->(Product)`,
`(Ticket)-[:IN_COMPONENT]->(Component)`, `(Ticket)-[:ROUTED_TO]->(Team)`,
`(Ticket)-[:DUPLICATE_OF]->(Ticket)`, `(Symptom)-[:INDICATES]->(Cause)`,
`(Cause)-[:HANDLED_BY]->(Team)`, `(Fix)-[:FIXES]->(Cause)`,
`(Fix)-[:DOCUMENTED_IN]->(Doc)`, `(Fix)-[:SUPERSEDES]->(Fix)`.

### 4 copy-paste Cypher recipes

**1. Find tickets by symptom**

```cypher
MATCH (t:Ticket)-[:REPORTS]->(s:Symptom)
WHERE s.name = 'login loop'
RETURN t.key AS ticket, t.title AS title, t.status AS status,
       t.severity AS severity, s.name AS symptom
ORDER BY ticket
```

**2. Causes behind a symptom**

```cypher
MATCH (s:Symptom)-[r:INDICATES]->(c:Cause)
WHERE s.name = 'login loop'
RETURN s.name AS symptom, c.name AS cause, c.description AS description,
       r.tickets AS agreeing_tickets
ORDER BY agreeing_tickets DESC
```

**3. Fixes and documentation for a cause**

```cypher
MATCH (f:Fix)-[:FIXES]->(c:Cause)
WHERE c.name = 'expired session cookie'
OPTIONAL MATCH (f)-[:DOCUMENTED_IN]->(d:Doc)
OPTIONAL MATCH (new:Fix)-[:SUPERSEDES]->(f)
RETURN f.key AS fix, f.title AS title, f.steps AS steps,
       f.verified AS verified, f.success_count AS successes,
       d.title AS runbook, d.section AS section,
       new.key AS superseded_by
ORDER BY f.verified DESC, f.success_count DESC
```

**4. Unresolved tickets**

```cypher
MATCH (t:Ticket)
WHERE t.status = 'investigating'
RETURN t.key AS ticket, t.title AS title, t.severity AS severity,
       t.created AS created
ORDER BY ticket
```
