import type { ReactNode } from "react";

/** An explanation the reader opens when they want it: one short question on the page, the text behind it. */
export function More({ label, children, testid }: { label: string; children: ReactNode; testid?: string }) {
  return (
    <details className="more" data-testid={testid}>
      <summary>
        <span className="more-icon" aria-hidden="true">
          ?
        </span>
        {label}
      </summary>
      <div className="more-body">{children}</div>
    </details>
  );
}
