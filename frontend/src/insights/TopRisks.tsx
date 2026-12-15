import type { Answer } from "@/api/types";
import { nodeName } from "@/graph/names";
import { PathLabel } from "@/shell/PathLabel";

export function TopRisks({ answer, onOpen }: { answer: Answer; onOpen?: (node: string) => void }) {
  return (
    <table className="risks">
      <colgroup>
        <col />
        <col className="num" />
        <col className="num" />
        <col className="num" />
        <col className="num" />
      </colgroup>
      <thead>
        <tr>
          <th>File</th>
          <th title="Commits that changed the file in the 12 months before the snapshot">Commits</th>
          <th title="Files that depend on it, directly or through other files">Used by</th>
          <th title="Commits × used by">Score</th>
          <th title="People who made those commits (bus factor): 1 means only one person has changed it">Authors</th>
        </tr>
      </thead>
      <tbody>
        {(answer.items ?? []).slice(0, 10).map((i) => {
          const path = nodeName(i.node);
          return (
            <tr key={i.node}>
              <td className="file">
                <button
                  type="button"
                  className="link mono"
                  title={path}
                  aria-label={path}
                  onClick={() => onOpen?.(i.node)}
                >
                  <PathLabel path={path} />
                </button>
              </td>
              <td>{i.commits}</td>
              <td>{i.transitive_dependents}</td>
              <td>{i.score}</td>
              <td>
                <span
                  className={`pill ${i.authors === 1 ? "cycle" : i.authors === 2 ? "heuristic" : "resolved"}`}
                  title={i.authors === 1 ? "only one person changed this file" : `${i.authors} people changed this file`}
                >
                  {i.authors}
                </span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
