import { findClues } from "../plain";

function ClueList({ title, clues, scale, side }) {
  return (
    <div>
      <h3>{title}</h3>
      {clues.length === 0 ? (
        <p className="clue-none">Nothing stood out.</p>
      ) : (
        <ul className="clues">
          {clues.map((clue) => (
            <li key={clue.title}>
              <strong>{clue.title}</strong>
              <span>{clue.text}</span>
              <span className="clue-bar" aria-hidden="true">
                <span className={`clue-fill clue-fill--${side}`} style={{ width: `${(Math.abs(clue.points) / scale) * 100}%` }} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Clues({ analysis, record }) {
  const { attack, normal } = findClues(analysis.contributions, record);
  const scale = Math.max(...[...attack, ...normal].map((clue) => Math.abs(clue.points)), 1);
  return (
    <div className="clue-columns">
      <ClueList title="Pointed to an attack" clues={attack} scale={scale} side="attack" />
      <ClueList title="Pointed to normal" clues={normal} scale={scale} side="normal" />
    </div>
  );
}
