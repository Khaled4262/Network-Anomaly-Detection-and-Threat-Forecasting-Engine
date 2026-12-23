import { useEffect, useMemo, useRef, useState } from "react";

const TOP = 16;
const BOTTOM = 34;
const LEFT = 64;
const RIGHT = 96;
const SPREAD = 14; // px a bundle of identical votes is allowed to fan out

function useSize(ref) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width: Math.round(width), height: Math.round(height) });
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ref]);
  return size;
}

// One line per tree: how sure it is that this is an attack after each question
// on the record's path from root to leaf.
export default function ForestChart({ analysis, votes, drawKey }) {
  const frame = useRef(null);
  const { width, height } = useSize(frame);
  const right = Math.max(LEFT + 1, width - RIGHT);
  const bottom = Math.max(TOP + 1, height - BOTTOM);
  const top = TOP + SPREAD;
  const floor = bottom - SPREAD;

  const lines = useMemo(() => {
    if (!width) return [];
    const depth = Math.max(...analysis.trees.map((tree) => tree.path.length - 1), 1);
    const middle = (analysis.trees.length - 1) / 2;
    return analysis.trees.map((tree, i) => {
      const nudge = ((i - middle) / middle) * SPREAD;
      const points = tree.path.map((p, step) => [
        LEFT + (step / depth) * (right - LEFT),
        floor - p * (floor - top) + nudge * Math.min(1, step / 3),
      ]);
      points.push([right, points.at(-1)[1]]);
      return {
        attack: tree.path.at(-1) > 0.5,
        d: points.map(([x, y], n) => `${n ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(""),
      };
    });
  }, [analysis, width, right, top, floor]);

  const total = analysis.trees.length;
  const start = floor - analysis.trees[0].path[0] * (floor - top);

  return (
    <div className="forest" ref={frame}>
      {width > 0 && (
        <>
          <svg
            key={drawKey}
            className="forest-lines"
            width={width}
            height={height}
            role="img"
            aria-label={`${votes} of ${total} trees end up saying attack and ${total - votes} say normal.`}
          >
            {[false, true].map((attack) => (
              <g key={String(attack)} className="votes">
                {lines.map((line, i) => line.attack === attack && (
                  <path key={i} d={line.d} className={attack ? "vote vote--attack" : "vote vote--normal"} />
                ))}
              </g>
            ))}
          </svg>
          <svg width={width} height={height} aria-hidden="true">
            <circle className="forest-start" cx={LEFT} cy={start} r="5" />
            <text x="0" y={top + 5}>Attack</text>
            <text x="0" y={floor + 5}>Normal</text>
            <text className="soft" x={LEFT} y={height - 6}>First question</text>
            {right - LEFT > 180 && <text className="soft" x={right} y={height - 6} textAnchor="end">Last question</text>}
            {[[votes, top], [total - votes, floor]].map(([number, y]) => (
              <g key={y} className={number ? "camp" : "camp camp--empty"}>
                <text className="camp-number" x={right + 14} y={y + 5}>{number}</text>
                <text className="soft" x={right + 14} y={y + 24}>{number === 1 ? "tree" : "trees"}</text>
              </g>
            ))}
          </svg>
        </>
      )}
    </div>
  );
}
