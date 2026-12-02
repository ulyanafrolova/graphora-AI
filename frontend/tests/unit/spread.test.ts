import { expect, test } from "vitest";

import { spread, type Box } from "@/graph/spread";

const overlap = (a: Box, b: Box, gap: number) =>
  Math.abs(a.x - b.x) * 2 < a.w + b.w + 2 * gap && Math.abs(a.y - b.y) * 2 < a.h + b.h + 2 * gap;

test("pills that overlap are pushed apart by the gap, the first in id order stays", () => {
  const a: Box = { id: "a", x: 0, y: 0, w: 100, h: 30 };
  const b: Box = { id: "b", x: 10, y: 0, w: 100, h: 30 };
  const out = spread([b, a, { id: "c", x: 500, y: 500, w: 80, h: 30 }], 8);
  expect(out.get("a")).toEqual({ x: 0, y: 0 });
  expect(out.get("c")).toEqual({ x: 500, y: 500 });
  expect(overlap(a, { ...b, ...out.get("b") }, 8)).toBe(false);
});

test("a crowded pile ends with no overlaps and the same result every time", () => {
  const boxes: Box[] = Array.from({ length: 30 }, (_, i) => ({
    id: `n${i}`,
    x: (i % 3) * 5,
    y: (i % 4) * 4,
    w: 90,
    h: 30,
  }));
  const out = spread(boxes, 8);
  const placed = boxes.map((b) => ({ ...b, ...out.get(b.id) }));
  for (const [i, p] of placed.entries()) for (const q of placed.slice(i + 1)) expect(overlap(p, q, 7.9)).toBe(false);
  expect(spread(boxes, 8)).toEqual(out);
});
