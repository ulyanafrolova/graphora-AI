import type { BoundingBox12, BoundingBoxWH, Core } from "cytoscape";
import { useEffect, useRef, useState } from "react";

import { COLOR } from "./style";

interface Frame {
  image: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** A picture of the whole graph with the visible part framed; pressing pans the main view there and dragging moves
 * it along. Grabbed inside the frame, the frame keeps its place under the pointer; a click without a drag still
 * centres the view there. */
export function Minimap({ cy, ready }: { cy: Core | null; ready: boolean }) {
  const [frame, setFrame] = useState<Frame | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const grab = useRef<{ x: number; y: number; moved: boolean } | null>(null); // pointer → view centre while dragging
  const bounds = useRef<(BoundingBox12 & BoundingBoxWH) | null>(null);
  useEffect(() => {
    if (cy === null || !ready) return;
    const all = cy.nodes().boundingBox({ includeLabels: false });
    bounds.current = all;
    let image = "";
    const update = () => {
      const view = cy.extent();
      const w = Math.max(all.w, 1);
      const h = Math.max(all.h, 1);
      setFrame({ image, x: (view.x1 - all.x1) / w, y: (view.y1 - all.y1) / h, w: view.w / w, h: view.h / h });
    };
    // the picture waits until the main view has been drawn
    const later = window.setTimeout(() => {
      image = cy.png({ full: true, maxWidth: 240, maxHeight: 150, bg: COLOR.bg });
      update();
    }, 300);
    update();
    cy.on("viewport", update);
    return () => {
      window.clearTimeout(later);
      cy.off("viewport", update);
    };
  }, [cy, ready]);
  // the box keeps its place before the picture exists, so the graph does not shrink after fitting
  if (frame === null) return <div className="minimap" aria-hidden="true" />;
  // the graph point under the pointer
  const at = (e: React.PointerEvent) => {
    const r = box.current?.getBoundingClientRect();
    const all = bounds.current;
    if (r === undefined || all === null) return null;
    return {
      x: all.x1 + ((e.clientX - r.left) / r.width) * all.w,
      y: all.y1 + ((e.clientY - r.top) / r.height) * all.h,
    };
  };
  const centre = (p: { x: number; y: number }) => {
    if (cy === null) return;
    cy.pan({ x: cy.width() / 2 - p.x * cy.zoom(), y: cy.height() / 2 - p.y * cy.zoom() });
  };
  const down = (e: React.PointerEvent) => {
    const p = at(e);
    if (cy === null || p === null) return;
    const view = cy.extent();
    const inside = p.x >= view.x1 && p.x <= view.x2 && p.y >= view.y1 && p.y <= view.y2;
    grab.current = inside
      ? { x: (view.x1 + view.x2) / 2 - p.x, y: (view.y1 + view.y2) / 2 - p.y, moved: false }
      : { x: 0, y: 0, moved: true };
    if (!inside) centre(p);
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const move = (e: React.PointerEvent) => {
    const p = at(e);
    if (grab.current === null || p === null) return;
    grab.current.moved = true;
    centre({ x: p.x + grab.current.x, y: p.y + grab.current.y });
  };
  const up = (e: React.PointerEvent) => {
    const p = at(e);
    if (grab.current?.moved === false && p !== null) centre(p);
    grab.current = null;
  };
  const clamp = (v: number) => `${Math.min(100, Math.max(0, v * 100))}%`;
  return (
    <div
      className="minimap"
      ref={box}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={() => (grab.current = null)}
      data-testid="minimap"
      role="presentation"
    >
      {frame.image !== "" && <img src={frame.image} alt="" />}
      <i style={{ left: clamp(frame.x), top: clamp(frame.y), width: clamp(frame.w), height: clamp(frame.h) }} />
    </div>
  );
}

export function download(name: string, href: string) {
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  a.click();
}
