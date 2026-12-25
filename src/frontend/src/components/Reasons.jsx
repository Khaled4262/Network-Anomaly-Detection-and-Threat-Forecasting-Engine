import { FIELDS_BY_NAME } from "../fields";
import FieldInput from "./FieldInput";

const points = (value) => {
  const rounded = (value * 100).toFixed(1);
  if (rounded === "0.0" || rounded === "-0.0") return "0.0";
  return value > 0 ? `+${rounded}` : rounded.replace("-", "\u2212");
};

// The prediction as a sum: where the forest starts, what each feature adds or
// removes, where it ends. `features` fixes the row order so rows don't jump
// around while someone is typing in one of them.
export default function Reasons({ analysis, features, values, errors, onChange }) {
  const byName = Object.fromEntries(analysis.contributions.map((c) => [c.feature, c.contribution]));
  const rest = analysis.contributions
    .filter((c) => !features.includes(c.feature))
    .reduce((sum, c) => sum + c.contribution, 0);
  const scale = Math.max(...Object.values(byName).map(Math.abs), Math.abs(rest), 0.05);
  const bar = (value) => (
    <td className="reason-bar" aria-hidden="true">
      <span
        className={value > 0 ? "push push--attack" : "push push--normal"}
        style={{ "--size": `${(Math.abs(value) / scale) * 50}%` }}
      />
    </td>
  );

  return (
    <table className="reasons">
      <thead>
        <tr>
          <th scope="col">Feature</th>
          <th scope="col">Value</th>
          <th scope="col" className="reason-axis">
            <span>Toward normal</span>
            <span>Toward attack</span>
          </th>
          <th scope="col" className="number">Points</th>
        </tr>
      </thead>
      <tbody>
        <tr className="reason-total">
          <th scope="row" colSpan={3}>Starting point: the attack share in training data</th>
          <td className="number">{(analysis.base_rate * 100).toFixed(1)}</td>
        </tr>
        {features.map((name) => (
          <tr key={name}>
            <th scope="row">{FIELDS_BY_NAME[name].label}</th>
            <td>
              <FieldInput
                field={FIELDS_BY_NAME[name]}
                id={`reason-${name}`}
                value={values[name]}
                error={errors[name]}
                onChange={onChange}
              />
            </td>
            {bar(byName[name])}
            <td className="number">{points(byName[name])}</td>
          </tr>
        ))}
        <tr>
          <th scope="row" colSpan={2}>The other {analysis.contributions.length - features.length} features</th>
          {bar(rest)}
          <td className="number">{points(rest)}</td>
        </tr>
        <tr className="reason-total">
          <th scope="row" colSpan={3}>Tree risk score</th>
          <td className="number">{(analysis.risk_score * 100).toFixed(1)}</td>
        </tr>
      </tbody>
    </table>
  );
}
