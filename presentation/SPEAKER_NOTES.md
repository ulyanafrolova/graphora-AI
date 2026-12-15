# Speaker notes — Graphora

Open `slides.html` in a browser; ← → or click to move; print to PDF for a handout.
About 10 minutes of slides, then the 6-minute demo (`DEMO_SCRIPT.md`).

## 1. Graphora

Introduce the team and the one-sentence idea. Graphora is infrastructure for coding agents, not another chat bot.

## 2. The problem

The bottleneck moved from writing code to knowing what it does. Stress the last point: the user cannot tell a fact from a guess.

## 3. Our idea

Four pillars. Each maps to a part of the system shown next.

## 4. System architecture

One source of truth: graph/queries.py. CLI, API, MCP and agents give byte-identical answers; tests assert that.

## 5. Analysis pipeline

Tree-sitter only parses. Resolution is our code, and it is where most of the project's effort went.

## 6. Evidence on every edge

Show the JSON, then the screenshot: clicking an import line in the UI shows exactly this record.

## 7. Three levels of confidence

This distinction runs through the whole product: graph, impact, agents' answers.

## 8. Exploring the graph

Left: 472 files as components that follow the folders. Right: impact of one file, 113 files, 33 of them only likely.

## 9. Change impact — what can this pull request break?

Built end to end during the last iteration, replacing an empty 'PR impact' placeholder. Honest scope: one snapshot, not a diff of two commits.

## 10. Agents: Explorer, Analyst, Reviewer

Emphasise that the Reviewer is not an LLM. That is the core of the design.

## 11. Claim verification instead of trust

Hallucination is not prevented by a better prompt but by not trusting the model's output at all.

## 12. MCP: the map for coding agents

One tool call replaces a long grep-and-read session. The next slides measure that.

## 13. Benchmark: method

Fairness: the only difference is the tool set. The ground truth does not come from the tool under test.

## 14. Benchmark: results

Read the numbers from the slide; they are generated from the raw results. State the limits yourself before anyone asks.

## 15. Limitations and next steps

We say what does not work. Honesty about coverage is one of the product's principles.

## 16. Conclusion

Close with the slogan and move to the demo (presentation/DEMO_SCRIPT.md).
