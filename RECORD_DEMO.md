# 90-second demo recording script (optional)

The submission already includes a working demo link. If you also want a video, record these steps in one take. Screen recorder: OBS Studio, Windows Game Bar (Win+G), or any screen recorder. Keep it 1–2 minutes, no music, no personal data.

## Setup (before recording)

```powershell
cd <repo folder>
$env:RELATE_BIN = "C:\Users\saami\AppData\Local\Programs\relate\relate.exe"
python -m triage_graph build --db graph/support.rl
```

## Script

1. **0:00–0:10 — Show the problem.** Open the GitHub Pages demo: https://abdullahsaami.github.io/triage-graph/. Say: "Text search cannot answer what breaks or what fixed it — the answer is in the connections."
2. **0:10–0:25 — Show the graph.** In the demo, click a `Symptom` node and trace `Symptom → Cause → Fix → Doc`. Say: "This is a Relate graph of support history, stored in one `.rl` file."
3. **0:25–0:45 — Live triage.** In PowerShell: `python -m triage_graph triage "webhook retries" -d graph/support.rl`. Point to the ranked cause, the verified fix, the runbook, and the confidence.
4. **0:45–1:00 — Superseded fix.** Run `python -m triage_graph fix "expired session cookie" -d graph/support.rl`. Show that F-002 is unverified and replaced by F-001.
5. **1:00–1:10 — Gaps.** Run `python -m triage_graph gaps -d graph/support.rl`. Show unresolved tickets and the symptom with no verified fix.
6. **1:10–1:25 — Agent access.** Run `python mcp/test_client.py`. Show the six named tools returned by `tools/list`.
7. **1:25–1:30 — Close.** "Everything runs locally on one Relate file; no server, no API key." Show the repo URL and topic tags.

Export as MP4, keep it under 2 minutes, and attach it to the Devpost submission. Show the same flow in `SUBMISSION.md`.
