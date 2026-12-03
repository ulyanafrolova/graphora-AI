/** A pill on the canvas: its centre and size. */
export interface Box {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Pushes overlapping boxes apart until `gap` pixels separate them. Of two overlapping boxes the one later in id
 * order moves, along the shorter overlap, so the result is the same on every load. Each pass compares only boxes
 * close along x (sorted sweep), so hundreds of pills stay fast. */
export function spread(boxes: Box[], gap: number, passes = 100): Map<string, { x: number; y: number }> {
  const items = boxes.map((b) => ({ ...b })).sort((a, b) => (a.id < b.id ? -1 : 1));
  const widest = Math.max(0, ...items.map((b) => b.w));
  for (let pass = 0; pass < passes; pass++) {
    let moved = false;
    const byX = [...items].sort((a, b) => a.x - b.x || (a.id < b.id ? -1 : 1));
    for (const [i, first] of byX.entries()) {
      for (let j = i + 1; j < byX.length; j++) {
        const second = byX[j];
        if (second === undefined || second.x - first.x >= widest + gap) break;
        const [a, b] = first.id < second.id ? [first, second] : [second, first];
        const ox = (a.w + b.w) / 2 + gap - Math.abs(b.x - a.x);
        const oy = (a.h + b.h) / 2 + gap - Math.abs(b.y - a.y);
        if (ox <= 0 || oy <= 0) continue;
        moved = true;
        if (ox < oy) b.x += (b.x >= a.x ? 1 : -1) * ox;
        else b.y += (b.y >= a.y ? 1 : -1) * oy;
      }
    }
    if (!moved) break;
  }
  return new Map(items.map((b) => [b.id, { x: b.x, y: b.y }]));
}
