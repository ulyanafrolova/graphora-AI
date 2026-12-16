"""Build slides.html and SPEAKER_NOTES.md. Benchmark numbers are read from bench/mcp-vs-grep/results/scores.json,
never typed by hand. usage: python3 presentation/build_slides.py"""

from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCORES = HERE.parent / "bench" / "mcp-vs-grep" / "results" / "scores.json"
scores = json.loads(SCORES.read_text()) if SCORES.is_file() else None
G = (scores or {}).get("by_group", {})
A, B = G.get("grep"), G.get("graphora")


def img(name: str, alt: str) -> str:
    return f'<img src="screenshots/{name}" alt="{html.escape(alt)}">'


def boxes(*steps: str, arrow: str = "→") -> str:
    between = f'<span class="arrow">{arrow}</span>' if arrow else ""
    return '<div class="flow">' + between.join(f'<div class="box">{s}</div>' for s in steps) + "</div>"


def bars(metric: str, label: str, fmt: str = "{:.2f}", best: str = "high") -> str:
    if not (A and B):
        return ""
    top = max(A[metric], B[metric]) or 1
    rows = ""
    for name, g, colour in (("grep tools", A, "#8b949e"), ("Graphora MCP", B, "#2f81f7")):
        rows += f'<div class="bar"><span>{name}</span><i style="width:{60 * g[metric] / top:.1f}%;background:{colour}"></i><b>{fmt.format(g[metric])}</b></div>'
    return f'<div class="chart"><h4>{label} <small>({best}er is better)</small></h4>{rows}</div>'


def results_table() -> str:
    if not scores:
        return "<p>Benchmark results are not available: run bench/mcp-vs-grep first.</p>"
    head = "<tr><th>Kind of question</th><th>grep: exact</th><th>grep: F1</th><th>Graphora: exact</th><th>Graphora: F1</th></tr>"
    body = ""
    for kind, groups in scores["by_kind"].items():
        a, b = groups.get("grep"), groups.get("graphora")
        if a and b:
            body += f"<tr><td>{kind}</td><td>{a['exact']}/{a['runs']}</td><td>{a['f1']:.2f}</td><td>{b['exact']}/{b['runs']}</td><td>{b['f1']:.2f}</td></tr>"
    return f"<table>{head}{body}</table>"


def headline() -> str:
    if not (A and B):
        return "Results pending."
    return (
        f"Exact answers: <b>{B['exact']}/{B['runs']}</b> with Graphora MCP vs <b>{A['exact']}/{A['runs']}</b> with grep tools · "
        f"mean F1 <b>{B['f1']:.2f}</b> vs <b>{A['f1']:.2f}</b> · unsupported files named: <b>{B['unsupported']}</b> vs <b>{A['unsupported']}</b> · "
        f"mean time <b>{B['seconds']:.0f} s</b> vs <b>{A['seconds']:.0f} s</b>"
    )


EDGE = """{
  "source": "file:backend/api/routes.py",
  "target": "file:backend/auth/service.py",
  "type": "imports",   "symbol": "AuthService",
  "line": 3,           "snapshot": "a3f9c1e…",
  "confidence": "resolved",
  "extractor": "python-adapter@0.5.0",
  "snippet_hash": "sha256:…"
}"""

SLIDES: list[tuple[str, str, str]] = [
    (
        "Graphora",
        '<p class="lead">AI agents generate answers.<br>Graphora gives them — and you — the facts.</p>'
        "<p>A deterministic, evidence-backed dependency graph of a repository,<br>AI agents whose claims are verified by code, and MCP for coding agents.</p>"
        '<p class="small">Anna Granos · Ulyana Frolova — AI Agents, Warsaw University of Technology, 2026</p>',
        "Introduce the team and the one-sentence idea. Graphora is infrastructure for coding agents, not another chat bot.",
    ),
    (
        "The problem",
        "<ul><li>AI agents now write code faster than people can understand and review it.</li>"
        "<li>Asking an agent about architecture gives a <b>one-off answer</b>: not reproducible, has to be checked again.</li>"
        "<li>Text search finds lines. A dependency question needs lines <b>resolved to files</b> and followed through many files.</li>"
        "<li>When the agent is wrong, nothing tells you which sentence was a guess.</li></ul>",
        "The bottleneck moved from writing code to knowing what it does. Stress the last point: the user cannot tell a fact from a guess.",
    ),
    (
        "Our idea",
        "<ul><li><b>Compute</b> the architecture once per commit, by code, with no model: the same commit always gives the same graph.</li>"
        "<li>Keep <b>evidence</b> on every link: file, line, commit, confidence.</li>"
        "<li>Let agents talk, but let <b>plain code verify</b> every claim; what cannot be proven is labelled a hypothesis.</li>"
        "<li>Serve the same facts to people (web UI) and to coding agents (MCP).</li></ul>"
        "<p class='note'>We do not compete with Claude Code or Cursor — we give them a map.</p>",
        "Four pillars. Each maps to a part of the system shown next.",
    ),
    (
        "System architecture",
        boxes("Source<br><small>GitHub commit · ZIP · folder</small>", "Analysis<br><small>no LLM, code never run</small>", "Graph + store<br><small>NetworkX · PostgreSQL</small>", "Queries<br><small>one module, pure code</small>")
        + "<p class='small'>↓ five surfaces, one query module</p>"
        + boxes("CLI", "HTTP API", "MCP server", "Agents + verifier", "Web UI", arrow="")
        + "<p>Every surface calls the same query code in <code>graph/</code>. The UI never computes a graph fact itself (a lint rule forbids graph traversal in the browser).</p>",
        "One source of truth: graph/queries.py. CLI, API, MCP and agents give byte-identical answers; tests assert that.",
    ),
    (
        "Analysis pipeline",
        boxes("ingest<br><small>fetch, safe unzip, limits</small>", "detect<br><small>language per file</small>", "adapters<br><small>Tree-sitter: imports, definitions</small>", "resolve<br><small>import → file, per language</small>", "build<br><small>sorted, canonical JSON</small>")
        + "<ul><li>Python, TypeScript/JavaScript and C# are fully analyzed; other languages are <i>detected only</i> and listed, never guessed.</li>"
        "<li>Resolution is the hard part: source roots, <code>tsconfig</code> paths, barrels, C# namespaces and type references.</li>"
        "<li>Config and project files are read as data: no Node, no <code>dotnet</code>, no <code>setup.py</code> run.</li></ul>",
        "Tree-sitter only parses. Resolution is our code, and it is where most of the project's effort went.",
    ),
    (
        "Evidence on every edge",
        f"<div class='two'><pre>{html.escape(EDGE)}</pre><div><ul><li><b>Provenance</b>: <code>file:line@snapshot</code></li><li><b>Extractor version</b>: which code produced it</li>"
        "<li><b>Snippet hash</b>: the line itself, so a citation cannot silently drift</li><li>Output is byte-for-byte deterministic: sorted, no timestamps</li></ul>"
        + img("06-code.png", "Code view with edge provenance")
        + "</div></div>",
        "Show the JSON, then the screenshot: clicking an import line in the UI shows exactly this record.",
    ),
    (
        "Three levels of confidence",
        "<table><tr><th>Level</th><th>Meaning</th><th>Shown as</th></tr>"
        "<tr><td><span class='pill ok'>resolved</span></td><td>The import is written in code and its target file was found by the language's rules.</td><td>solid line · “fact”</td></tr>"
        "<tr><td><span class='pill warn'>heuristic</span></td><td>A likely link the code does not state, e.g. a frontend call matched to a backend route by URL.</td><td>dashed line · “likely”</td></tr>"
        "<tr><td><span class='pill'>unresolved</span></td><td>The target could not be determined (dynamic import, missing file, another project).</td><td>counted and listed, never linked</td></tr></table>"
        "<p class='note'>A chain that passes through one heuristic link is itself only “likely”. Graphora never turns a guess into a fact.</p>",
        "This distinction runs through the whole product: graph, impact, agents' answers.",
    ),
    (
        "Exploring the graph",
        "<div class='two'>" + img("02-graph-system.png", "System level: components") + img("05-graph-impact.png", "Impact mode on a file") + "</div>"
        "<p>System → component → file. <b>Impact mode</b>: every file that depends on the selected one, with the chain of imports as proof. Also: cycles with a suggested cut, hotspots = commits × dependents.</p>",
        "Left: 472 files as components that follow the folders. Right: impact of one file, 113 files, 33 of them only likely.",
    ),
    (
        "Change impact — what can this pull request break?",
        img("11-change-impact.png", "Change impact screen")
        + "<p>New in this iteration: one question for a <b>set</b> of changed files — affected files, the chain of imports for each, and the <b>tests to run</b>. Same code behind CLI, HTTP, MCP and UI.</p>",
        "Built end to end during the last iteration, replacing an empty 'PR impact' placeholder. Honest scope: one snapshot, not a diff of two commits.",
    ),
    (
        "Agents: Explorer, Analyst, Reviewer",
        boxes("<b>Explorer</b><br><small>model · finds files and names</small>", "<b>Analyst</b><br><small>model · graph queries → claims with citations</small>", "<b>Reviewer</b><br><small>plain code · checks every claim</small>")
        + "<ul><li>A LangGraph state machine; one local model (Ollama, <code>qwen3</code>) serves both model roles.</li>"
        "<li>Budget: 15 tool calls, 2 revisions. Tools are read-only.</li>"
        "<li>A rejected claim goes back for more evidence; if it still fails it is kept as a <b>hypothesis</b>, with the reason.</li>"
        "<li>The trace is streamed to the UI: every tool call and every verdict is visible.</li></ul>",
        "Emphasise that the Reviewer is not an LLM. That is the core of the design.",
    ),
    (
        "Claim verification instead of trust",
        "<div class='two'><div><ul><li>The model must state each fact as a <b>structured claim</b>: kind, file, line, target.</li>"
        "<li>The verifier checks: file in the snapshot? name on that line? link in the graph? number equal to the graph's answer?</li>"
        "<li>18 distinct rejection reasons, shown to the user in words.</li>"
        "<li>The answer separates <span class='pill ok'>verified facts</span> <span class='pill warn'>likely</span> <span class='pill warn'>hypotheses</span>.</li>"
        "<li>Prompt injection: file text is data; an injected claim still has to pass the verifier.</li></ul></div>"
        + img("07-ask.png", "Ask agents screen")
        + "</div>",
        "Hallucination is not prevented by a better prompt but by not trusting the model's output at all.",
    ),
    (
        "MCP: the map for coding agents",
        "<div class='two'><div><ul><li><code>graphora mcp</code>: 12 read-only tools over stdio — dependents, impact, change_impact, cycles, definitions, hotspots, …</li>"
        "<li>One snapshot per server: answers are reproducible.</li>"
        "<li>Every answer carries <code>file:line</code>, confidence and a completeness note.</li></ul>"
        "<pre>claude mcp add graphora -- uv run graphora mcp \\\n  --graph project.json</pre></div>"
        + img("13-mcp.png", "MCP page")
        + "</div>",
        "One tool call replaces a long grep-and-read session. The next slides measure that.",
    ),
    (
        "Benchmark: method",
        "<ul><li><b>Question:</b> does the graph improve an agent's answers about architecture, compared with grep and file reads?</li>"
        "<li><b>Same</b> model (<code>qwen3:4b</code>, local, temperature 0), prompt, budgets (12 tool calls, 300 s, 4,000 characters per result), repository and commit.</li>"
        "<li><b>Group A:</b> grep, list_files, read_file. <b>Group B:</b> the real Graphora MCP server.</li>"
        "<li><b>12 questions</b>: dependents, dependencies, transitive impact, cycles, definitions, reachability — all scored by code (precision, recall, F1).</li>"
        "<li><b>Ground truth without Graphora:</b> Python <code>ast</code>; compared with Graphora's graph: 237 links, <b>0 differences</b>.</li></ul>",
        "Fairness: the only difference is the tool set. The ground truth does not come from the tool under test.",
    ),
    (
        "Benchmark: results",
        f"<p class='note'>{headline()}</p><div class='two'><div>{bars('f1', 'Mean F1')}{bars('seconds', 'Mean seconds per question', '{:.0f}', 'low')}{bars('tool_calls', 'Mean tool calls', '{:.1f}', 'low')}</div><div>{results_table()}</div></div>"
        "<p class='small'>One repository (78 Python files), one small local model, 12 structural questions, one trial each. On the two largest impact questions both groups ran out of time and scored 0. Raw runs: bench/mcp-vs-grep/results.</p>",
        "Read the numbers from the slide; they are generated from the raw results. State the limits yourself before anyone asks.",
    ),
    (
        "Limitations and next steps",
        "<div class='two'><div><h4>Limits today</h4><ul><li>Static analysis: dynamic imports and reflection are counted as unresolved, not seen.</li>"
        "<li>File-level links: impact is an upper bound (“may be affected”).</li><li>Three fully analyzed languages.</li>"
        "<li>Small local models are slow; the benchmark is small.</li><li>Security screen is planned, not built.</li></ul></div>"
        "<div><h4>Next</h4><ul><li>Semantic search (GraphRAG), already in review.</li><li>Architecture diff between two snapshots for real pull requests.</li>"
        "<li>Call-level graph → narrower impact, attack-surface paths.</li><li>A larger benchmark: more repositories, models and trials.</li></ul></div></div>",
        "We say what does not work. Honesty about coverage is one of the product's principles.",
    ),
    (
        "Conclusion",
        "<ul><li>A <b>deterministic graph with evidence</b> on every edge, for Python, TS/JS and C#.</li>"
        "<li><b>Agents whose claims are verified by code</b>; facts, likely and hypotheses are never mixed.</li>"
        "<li><b>MCP</b>: the same facts for external coding agents — measured against grep-based exploration.</li>"
        "<li>~2,400 backend tests, 137 UI unit tests, 24 end-to-end tests.</li></ul>"
        "<p class='lead'>AI agents generate answers. Graphora gives them — and you — the facts.</p><p>Live demo →</p>",
        "Close with the slogan and move to the demo (presentation/DEMO_SCRIPT.md).",
    ),
]

CSS = """
*{box-sizing:border-box}body{margin:0;background:#0b0e14;color:#e6edf3;font:22px/1.45 -apple-system,"Segoe UI",Inter,Helvetica,Arial,sans-serif}
section{display:none;min-height:100vh;padding:5vh 7vw;flex-direction:column;justify-content:center}section.on{display:flex}
h1{font-size:44px;margin:0 0 26px}h1 span{color:#2f81f7}h4{margin:14px 0 6px}ul{margin:0;padding-left:26px}li{margin-bottom:12px}
.lead{font-size:34px;font-weight:600;line-height:1.25}.small,small{font-size:15px;color:#8b949e}.note{border-left:4px solid #2f81f7;background:#12161e;padding:12px 18px;border-radius:8px}
pre,code{font-family:"SF Mono",Menlo,Consolas,monospace}pre{background:#12161e;border:1px solid #262c36;border-radius:8px;padding:16px;font-size:16px;overflow:auto}
img{max-width:100%;max-height:52vh;border:1px solid #262c36;border-radius:8px}.two{display:grid;grid-template-columns:1fr 1fr;gap:28px;align-items:start}
.flow{display:flex;align-items:stretch;gap:10px;margin:12px 0 18px;flex-wrap:wrap}.box{flex:1;min-width:150px;background:#12161e;border:1px solid #3a4250;border-radius:8px;padding:14px;text-align:center}
.arrow{align-self:center;color:#8b949e}table{border-collapse:collapse;width:100%;font-size:18px}td,th{border-bottom:1px solid #262c36;padding:9px 8px;text-align:left}th{color:#8b949e;font-size:14px;text-transform:uppercase}
.pill{border:1px solid #3a4250;border-radius:999px;padding:1px 12px;font-size:16px;color:#8b949e}.pill.ok{color:#3fb950;border-color:#3fb950}.pill.warn{color:#d29922;border-color:#d29922}
.chart{margin-bottom:14px}.bar{display:grid;grid-template-columns:150px 1fr 70px;align-items:center;gap:8px;font-size:17px;margin:4px 0}.bar i{display:block;height:18px;border-radius:4px}
footer{position:fixed;bottom:14px;right:22px;color:#5c6370;font-size:14px}
@media print{section{display:flex;page-break-after:always;min-height:100vh}footer{display:none}}
"""
JS = """
const s=[...document.querySelectorAll('section')];let i=Math.max(0,Math.min(s.length-1,(+location.hash.slice(1)||1)-1));
function show(){s.forEach((e,n)=>e.classList.toggle('on',n===i));location.hash=i+1;document.querySelector('footer').textContent=(i+1)+' / '+s.length+'  ·  ← → to move'}
addEventListener('keydown',e=>{if(['ArrowRight','PageDown',' '].includes(e.key))i=Math.min(s.length-1,i+1);if(['ArrowLeft','PageUp'].includes(e.key))i=Math.max(0,i-1);show()});
addEventListener('click',e=>{if(e.target.closest('a'))return;i=Math.min(s.length-1,i+1);show()});show();
"""

page = ["<!doctype html><html lang='en'><meta charset='utf-8'><title>Graphora — final presentation</title>", f"<style>{CSS}</style>"]
for n, (title, body, _) in enumerate(SLIDES):
    heading = "graph<span>ora</span>" if n == 0 else html.escape(title)
    page.append(f"<section><h1>{heading}</h1>{body}</section>")
page.append(f"<footer></footer><script>{JS}</script></html>")
(HERE / "slides.html").write_text("\n".join(page), encoding="utf-8")

notes = ["# Speaker notes — Graphora", "", "Open `slides.html` in a browser; ← → or click to move; print to PDF for a handout.", "About 10 minutes of slides, then the 6-minute demo (`DEMO_SCRIPT.md`).", ""]
for n, (title, _, note) in enumerate(SLIDES, 1):
    notes += [f"## {n}. {title}", "", note, ""]
(HERE / "SPEAKER_NOTES.md").write_text("\n".join(notes), encoding="utf-8")
print(f"{len(SLIDES)} slides; benchmark numbers: {'yes' if scores else 'not yet'}")
