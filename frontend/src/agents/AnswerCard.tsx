import { Link } from "react-router";

import type { AnswerPart, AskResult, ClaimStep } from "@/api/types";
import { Term } from "@/shell/Term";
import { DEFAULT, toPath, type RouteState } from "@/state/route";

export function citeParts(cite: string): { path: string; line: number | null; commit: string } {
  const at = cite.lastIndexOf("@");
  const where = at < 0 ? cite : cite.slice(0, at);
  const m = /^(.*):(\d+)$/.exec(where);
  return { path: m?.[1] ?? where, line: m?.[2] ? Number(m[2]) : null, commit: at < 0 ? "" : cite.slice(at + 1) };
}

/** Why the reviewer could not prove a claim, in words (the verifier's reason codes). */
const REASONS: Record<string, string> = {
  invalid_claim: "the claim was not in a form that can be checked",
  no_citation: "no file and line were cited",
  snapshot_mismatch: "the citation is for another snapshot",
  file_not_in_snapshot: "the cited file is not in this snapshot",
  file_not_analyzed: "the cited file is not analyzed (its language is detected only)",
  target_not_found: "the target is not in the graph",
  no_edge: "the graph has no such link",
  import_unresolved: "the import is unresolved, so its target is not known",
  edge_not_on_line: "the link exists, but not on the cited line",
  name_not_imported: "the cited import does not bring in that name",
  text_unavailable: "the file text is not stored, so the line could not be read",
  line_out_of_range: "the cited line does not exist in the file",
  symbol_not_on_line: "the cited line does not contain the name",
  definition_not_in_graph: "the graph has no such definition",
  count_mismatch: "the number differs from the graph's answer",
  not_in_result: "the graph's answer does not contain it",
  rank_mismatch: "the rank differs from the graph's answer",
  history_unavailable: "the git history of this snapshot is not available",
};

export function reasonText(reason: string | null | undefined): string {
  if (!reason) return "not proven from the graph";
  return REASONS[reason] ?? reason.replace(/_/g, " ");
}

/** What the verifier checks for each kind of claim (verify/claims.py). */
const CHECKED: Record<string, string> = {
  dependency: "the file, the line and the link exist in this snapshot",
  chain: "every link of the chain exists in this snapshot, on its cited line",
  definition: "the graph has this definition in the cited file",
  mention: "the cited line of the stored file contains the name",
  query: "the graph's answer to this question contains it",
};

const ENDS: Record<string, string> = {
  answered: "",
  no_claims: "",
  revisions_spent: "The reviewer's revisions ran out with claims still unproven; they are kept as hypotheses.",
  budget_spent: "The tool-call budget ran out, so the answer may be incomplete.",
  model_budget_spent: "The model-call budget ran out, so the answer may be incomplete.",
  model_failed: "The model failed during the run; only what was checked before is shown.",
  stopped: "The run was stopped before it finished.",
};

function codeLink(route: RouteState, path: string, line: number): string {
  return toPath({ ...DEFAULT, repository: route.repository, snapshot: route.snapshot, screen: "code", path, line });
}

function Cite({ part, route }: { part: AnswerPart; route: RouteState }) {
  const c = citeParts(part.cite);
  if (c.line === null) return <span className="mono muted">{part.cite}</span>;
  return (
    <Link className="mono" to={codeLink(route, c.path, c.line)} title="Open the cited line">
      {`${c.path}:${c.line}`}
    </Link>
  );
}

function Steps({ steps, route, linked }: { steps: ClaimStep[]; route: RouteState; linked: boolean }) {
  return (
    <ol className="evidence-steps">
      {steps.map((s, i) => (
        <li key={i} className="mono">
          {linked && s.line !== undefined ? (
            <Link to={codeLink(route, s.path, s.line)}>{`${s.path}:${s.line}`}</Link>
          ) : (
            <span>{s.line !== undefined ? `${s.path}:${s.line}` : s.path}</span>
          )}
          {s.name && <span className="muted"> name {s.name}</span>}
          {s.target && <span className="muted"> → {s.target.replace(/^file:/, "")}</span>}
        </li>
      ))}
    </ol>
  );
}

/** What was checked for one statement: the claim as the analyst made it, its cited lines and the verdict. */
function Evidence({ part, route, verdict }: { part: AnswerPart; route: RouteState; verdict: "verified" | "likely" | "hypothesis" }) {
  const steps = part.claim.steps ?? [];
  return (
    <details className="evidence">
      <summary>Evidence</summary>
      <dl>
        <dt>Claim</dt>
        <dd>
          {part.claim.statement} <span className="muted">({part.claim.kind})</span>
        </dd>
        {steps.length > 0 && (
          <>
            <dt>{verdict === "hypothesis" ? "Cited (not confirmed)" : "Cited lines"}</dt>
            <dd>
              <Steps steps={steps} route={route} linked={verdict !== "hypothesis"} />
            </dd>
          </>
        )}
        <dt>Reviewer</dt>
        <dd>
          {verdict === "verified" && `verified by code: ${CHECKED[part.claim.kind] ?? "it matches the graph of this snapshot"}`}
          {verdict === "likely" && "checked by code, but the link is heuristic: likely, not written in code"}
          {verdict === "hypothesis" && `not proven — ${reasonText(part.reason)}`}
        </dd>
        <dt>Snapshot</dt>
        <dd className="mono">{part.claim.snapshot}</dd>
      </dl>
    </details>
  );
}

export function AnswerCard({ result, route, model }: { result: AskResult; route: RouteState; model: string | null }) {
  const a = result.answer;
  const [facts, likely, hypotheses] = [a.facts.length, a.likely.length, a.hypotheses.length];
  const end = ENDS[a.end] ?? `The run ended early (${a.end}).`;
  return (
    <section className="panel answer">
      <div className="answer-head">
        {facts > 0 ? (
          <span className="pill verified" data-testid="verdict-summary">
            ✓ {facts} verified {facts === 1 ? "fact" : "facts"}
          </span>
        ) : (
          <span className="pill" data-testid="verdict-summary">
            no verified facts
          </span>
        )}
        {likely > 0 && <span className="pill heuristic">{likely} likely</span>}
        {hypotheses > 0 && (
          <span className="pill hypothesis">
            {hypotheses} {hypotheses === 1 ? "hypothesis" : "hypotheses"}
          </span>
        )}
        <span className="muted">{`${a.counts.tool_calls} tool calls · ${a.counts.revisions} revisions · ${model ?? "model"}`}</span>
      </div>
      <p className="summary">{a.summary}</p>
      <p className="muted small">
        {a.summary_source === "model"
          ? "The summary is worded by the model from the checked statements below; the statements are what was verified."
          : "The summary was built by code from the checked statements below."}
      </p>
      {end && <p className="issue">{end}</p>}
      {facts + likely + hypotheses === 0 && (
        <p className="muted">
          The agents made no statement that could be checked against the graph. Try naming a file, or ask about
          dependencies, impact or cycles.
        </p>
      )}
      {facts > 0 && (
        <h3 className="label">
          <Term k="fact">Verified facts</Term>
        </h3>
      )}
      {a.facts.map((f) => (
        <div key={f.cite + f.text} className="fact" data-testid="fact">
          <div className="fact-line">
            <span className="check" aria-label="verified">
              ✓
            </span>{" "}
            <Cite part={f} route={route} /> <span>{f.text}</span>
            <span className="mono muted" title={citeParts(f.cite).commit}>
              {citeParts(f.cite).commit.slice(0, 16)}
            </span>
          </div>
          <Evidence part={f} route={route} verdict="verified" />
        </div>
      ))}
      {likely > 0 && (
        <h3 className="label">
          <Term k="likely">Likely</Term> · rests on a heuristic link
        </h3>
      )}
      {a.likely.map((f) => (
        <div key={f.cite + f.text} className="fact likely" data-testid="likely">
          <div className="fact-line">
            <span className="pill heuristic">likely</span> <Cite part={f} route={route} /> <span>{f.text}</span>
          </div>
          <Evidence part={f} route={route} verdict="likely" />
        </div>
      ))}
      {hypotheses > 0 && (
        <h3 className="label">
          <Term k="hypothesis">Hypotheses</Term> · not proven, do not rely on them
        </h3>
      )}
      {a.hypotheses.map((h) => (
        <div key={h.cite + h.text} className="hypothesis" data-testid="hypothesis">
          <div>{`⚠ Hypothesis — ${h.text}. Not statically proven.`}</div>
          <div className="why">Why: {reasonText(h.reason)}.</div>
          <Evidence part={h} route={route} verdict="hypothesis" />
        </div>
      ))}
    </section>
  );
}

export function citedFiles(result: AskResult): string[] {
  const parts = [...result.answer.facts, ...result.answer.likely];
  return [...new Set(parts.map((p) => citeParts(p.cite).path).filter((p) => p && !p.includes("(")))].sort();
}
