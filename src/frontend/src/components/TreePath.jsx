import { FIELDS_BY_NAME } from "../fields";

const trim = (value) => Number(value.toFixed(3)).toLocaleString("en-US", { maximumFractionDigits: 3 });

function question(column, threshold) {
  const field = FIELDS_BY_NAME[column.feature];
  if (column.category !== null) return `${field.label} is ${column.category}?`;
  if (field.type === "select") return `${field.label}?`;
  // Whole-number features split halfway between integers, so 28.5 means 29+.
  if (field.type === "number-int") return `${field.label} at least ${trim(Math.floor(threshold) + 1)}?`;
  return `${field.label} above ${trim(threshold)}?`;
}

export default function TreePath({ analysis, tree, onSelect }) {
  const { path, splits } = analysis.trees[tree];
  const count = analysis.trees.length;
  const attack = path.at(-1) > 0.5;

  return (
    <div className="tree-path">
      <div className="tree-head">
        <h3>Tree {tree + 1} votes {attack ? "attack" : "normal"}</h3>
        <div className="stepper">
          <button type="button" className="button" onClick={() => onSelect((tree + count - 1) % count)}>Previous</button>
          <button type="button" className="button" onClick={() => onSelect((tree + 1) % count)}>Next tree</button>
        </div>
      </div>
      <ol className="questions" tabIndex={0} aria-label={`Questions tree ${tree + 1} asked`}>
        {splits.map(([column, threshold, wentLeft], i) => (
          <li key={i}>
            <span className="question">{question(analysis.columns[column], threshold)}</span>
            <span className="answer">{wentLeft ? "No" : "Yes"}</span>
            <span className="belief">
              <span className={path[i + 1] > 0.5 ? "belief-attack" : "belief-normal"} style={{ width: `${path[i + 1] * 100}%` }} />
            </span>
            <span className="number">{Math.round(path[i + 1] * 100)}%</span>
          </li>
        ))}
      </ol>
      <p className="note">The percentage is the share of attacks among training records that gave the same answers.</p>
    </div>
  );
}
