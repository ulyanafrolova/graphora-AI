export function nodeName(id: string): string {
  if (id.startsWith("file:")) return id.slice(5);
  if (id.startsWith("ext:")) return id.split(":").slice(2).join(":");
  return id.replace(/^[a-z]+:/, "");
}

/** A file path as its name and the folder it is in ("" at the root). */
export function splitPath(path: string): { name: string; dir: string } {
  const slash = path.lastIndexOf("/");
  return slash < 0 ? { name: path, dir: "" } : { name: path.slice(slash + 1), dir: path.slice(0, slash) };
}

const LABEL_MAX = 32;
const GENERIC = new Set(["repo", "src", "lib", "app", "packages", "source", "."]);

/** Short names for the graph: the last folder that says something ("…/csharp-basic/repo/App" is "csharp-basic"),
 * with the folders after it when two components would read the same. The panel shows the whole name. */
export function componentLabels(names: string[]): string[] {
  const split = names.map((name) => {
    const [path = "", suffix = ""] = name.split(/(?= · \d+$)/);
    const parts = path.split("/");
    let at = parts.length - 1;
    while (at > 0 && GENERIC.has(parts[at] ?? "")) at -= 1;
    return { parts, at, suffix };
  });
  const short = split.map(({ parts, at }) => parts[at] ?? "");
  return split.map(({ parts, at, suffix }, i) => {
    const twin = short.some((s, j) => j !== i && s === short[i]);
    const name = twin ? parts.slice(at).join("/") : short[i];
    return fit(`${name === "." ? "(root)" : name}${suffix}`);
  });
}

function fit(label: string): string {
  return label.length <= LABEL_MAX ? label : `…${label.slice(label.length - LABEL_MAX + 1)}`;
}

/** Why a component may show few links: its imports that point nowhere (counted by the service). */
export function missingLinks(unresolved: number | undefined): string | null {
  if (!unresolved) return null;
  const one = unresolved === 1;
  return `${unresolved} import${one ? "" : "s"} of these files ${one ? "is" : "are"} not resolved, so links between files may be missing.`;
}
