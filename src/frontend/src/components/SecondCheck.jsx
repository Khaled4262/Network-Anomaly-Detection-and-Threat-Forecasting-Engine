import { findOddities } from "../plain";

// Where the record falls between "like normal traffic" and "nothing like it".
// The scale is logarithmic with the alarm line in the middle.
export default function SecondCheck({ check, record }) {
  const ratio = Math.log10(Math.max(check.score, 1e-9) / check.threshold);
  const position = Math.min(98, Math.max(2, 50 + ratio * 25));
  const odd = check.unusual ? findOddities(check.drivers, record) : [];

  return (
    <div className="second">
      <h2 className="second-title">Second check: does it look like normal traffic?</h2>
      <div
        className="meter"
        role="img"
        aria-label={check.unusual ? "Unlike normal traffic, past the alarm line" : "Like normal traffic, short of the alarm line"}
      >
        <span className="meter-line" />
        <span className={`meter-dot ${check.unusual ? "meter-dot--attack" : ""}`} style={{ left: `${position}%` }} />
      </div>
      <div className="meter-ends" aria-hidden="true">
        <span>Looks normal</span>
        <span>Looks unusual</span>
      </div>
      {odd.length > 0 && (
        <p className="second-odd">
          <strong>What looked odd:</strong> {odd.map((clue) => clue.text).join(" ")}
        </p>
      )}
    </div>
  );
}
