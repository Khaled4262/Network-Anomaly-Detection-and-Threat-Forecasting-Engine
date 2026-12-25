import { useRef, useState } from "react";
import { ATTACK_NOTES } from "../attacks";
import { flagged, percent, scoreAt } from "../verdict";

const number = (value) => value.toLocaleString("en-US");
const BIN = 2;

// Records per 2-point band of risk. above[k] counts scores strictly over k%,
// so exact zeros are whatever is left over and belong in the first band.
function toBins(total, above) {
  return Array.from({ length: 100 / BIN }, (_, i) => {
    const from = i === 0 ? total : above[i * BIN];
    return from - above[(i + 1) * BIN];
  });
}

function RiskHistogram({ evaluation, threshold }) {
  const [active, setActive] = useState(null);
  const plot = useRef(null);
  const attackTotal = evaluation.attacks.reduce((sum, row) => sum + row.total, 0);
  const attackAbove = evaluation.normal.above.map((_, k) => evaluation.attacks.reduce((sum, row) => sum + row.above[k], 0));
  const attacks = toBins(attackTotal, attackAbove);
  const normals = toBins(evaluation.normal.total, evaluation.normal.above);
  // Square-root heights: the end bands hold thousands and the middle ones
  // dozens, and the middle is where the threshold does its work.
  const peak = Math.sqrt(Math.max(...attacks, ...normals));
  const height = (count) => `${(Math.sqrt(count) / peak) * 100}%`;

  return (
    <figure className="histogram">
      <figcaption>
        <h3>Where the tree vote alone puts the test records</h3>
        <p className="key">
          <span className="swatch swatch--attack" /> Real attacks
          <span className="swatch swatch--normal" /> Real normal traffic
        </p>
      </figcaption>
      <div
        className="histogram-plot"
        ref={plot}
        onPointerMove={(event) => {
          const box = plot.current.getBoundingClientRect();
          const band = Math.floor(((event.clientX - box.left) / box.width) * attacks.length);
          setActive(Math.min(attacks.length - 1, Math.max(0, band)));
        }}
        onPointerLeave={() => setActive(null)}
        aria-hidden="true"
      >
        {attacks.map((count, i) => (
          <div key={i} className={`band ${active === i ? "band--active" : ""}`}>
            <div className="band-up"><span style={{ height: height(count) }} /></div>
            <div className="band-down"><span style={{ height: height(normals[i]) }} /></div>
          </div>
        ))}
        <div className={`histogram-line ${threshold > 60 ? "histogram-line--flip" : ""}`} style={{ left: `${threshold}%` }}>
          <span>Alarm above {threshold}%</span>
        </div>
      </div>
      <div className="histogram-axis" aria-hidden="true">
        <span>0% risk</span>
        <span>50%</span>
        <span>100%</span>
      </div>
      <p className="note histogram-read">
        {active === null
          ? "Bar heights use a square-root scale so small groups stay visible."
          : `${active * BIN} to ${(active + 1) * BIN}% risk: ${number(attacks[active])} attacks, ${number(normals[active])} normal`}
      </p>
      <details className="data-table">
        <summary>Show as a table</summary>
        <table>
          <thead><tr><th scope="col">Risk</th><th scope="col" className="number">Attacks</th><th scope="col" className="number">Normal</th></tr></thead>
          <tbody>
            {attacks.map((count, i) => (
              <tr key={i}>
                <th scope="row">{i * BIN} to {(i + 1) * BIN}%</th>
                <td className="number">{number(count)}</td>
                <td className="number">{number(normals[i])}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

function AttackTable({ title, summary, rows, threshold }) {
  return (
    <table className="attack-table">
      <caption>
        <strong>{title}</strong>
        <span>{percent(summary.recall)} of {number(summary.total)} caught</span>
      </caption>
      <thead>
        <tr>
          <th scope="col">Attack</th>
          <th scope="col">Share caught</th>
          <th scope="col" className="number">Caught</th>
          <th scope="col" className="number">Records</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const recall = flagged(row, threshold) / row.total;
          return (
            <tr key={row.name}>
              <th scope="row">
                {row.name}
                <small>{ATTACK_NOTES[row.name]}</small>
              </th>
              <td><span className="recall"><span style={{ width: `${recall * 100}%` }} /></span></td>
              <td className="number">{percent(recall)}</td>
              <td className="number">{number(row.total)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

// The full test-set results, for readers who want more than the summary.
export default function Evidence({ evaluation, threshold, onThreshold }) {
  const score = scoreAt(evaluation, threshold);
  const [showAll, setShowAll] = useState(false);
  const visible = (seen) => evaluation.attacks.filter((row) => row.seen === seen && (showAll || row.total >= 100));

  return (
    <div className="evidence">
      <div className="threshold">
        <label htmlFor="threshold">Raise the alarm above</label>
        <input
          id="threshold"
          type="range"
          min="1"
          max="99"
          value={threshold}
          aria-valuetext={`${threshold}% risk`}
          onChange={(event) => onThreshold(Number(event.target.value))}
        />
        <output htmlFor="threshold">{threshold}% risk</output>
      </div>

      <dl className="scores">
        <div>
          <dt>Attacks caught</dt>
          <dd>{percent(score.recall, 1)}</dd>
          <dd className="score-detail">{number(score.caught)} of {number(score.total)}</dd>
        </div>
        <div>
          <dt>Normal traffic flagged</dt>
          <dd>{percent(score.falseAlarmRate, 1)}</dd>
          <dd className="score-detail">{number(score.falseAlarms)} of {number(score.normalTotal)}</dd>
        </div>
        <div>
          <dt>Alarms that are real</dt>
          <dd>{score.precision === null ? "None" : percent(score.precision, 1)}</dd>
          <dd className="score-detail">{number(score.caught + score.falseAlarms)} alarms raised</dd>
        </div>
      </dl>

      <RiskHistogram evaluation={evaluation} threshold={threshold} />

      <div className="attack-tables">
        <AttackTable title="Attacks it trained on" summary={score.seen} rows={visible(true)} threshold={threshold} />
        <AttackTable title="Attacks it had never seen" summary={score.unseen} rows={visible(false)} threshold={threshold} />
      </div>
      <button type="button" className="button" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
        {showAll ? "Hide types with under 100 records" : `Show all ${evaluation.attacks.length} attack types`}
      </button>

      <p className="note evidence-note">
        Pick a threshold here and you have tuned on the test set, so expect worse results on new traffic.
        Risk is the average of all 100 trees, which is almost always the same as the share that vote attack. Caught
        and flagged counts include the second check.
      </p>
    </div>
  );
}
